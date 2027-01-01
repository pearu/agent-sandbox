#!/usr/bin/env bats
# transitional: 6
# `asb --check` puts to a launch's own deciding the words that bash hands a launch (_as_launch_question), and makes
# them itself, as bash goes no further for it (agent_sandbox/entry.py, _asks). So the two are held to each other here.

setup() {
  load "$BATS_TEST_DIRNAME/../helpers/common"
  make_harness
  PROJ="$(cd "$H/proj" && pwd -P)"
}

# same [VAR=value ...] -- WORD... : by the line of WORDs, are the words of --check those of the launch?
same() {
  local -a envs=()
  while [[ "$1" != -- ]]; do envs+=("$1") && shift; done
  shift
  local py
  py="$(readlink -f "$H/home/.local/share/agent-sandbox/python-env/current")/env/bin/python3"
  # shellcheck disable=SC2034 # engine_cmd's
  local AGENT_SANDBOX_TEST_PYTHON="$py $BATS_TEST_DIRNAME/../helpers/spy-question.py"
  rm -rf "$H/spy" && mkdir "$H/spy"
  run_engine SPY_DIR="$H/spy" "${envs[@]}" -- asb "$@" --check claude
  [ "$status" -eq 0 ] || echo "$output"
  [ "$status" -eq 0 ]
  CHECKED="$output"
  run_engine SPY_DIR="$H/spy" "${envs[@]}" -- asb "$@" claude --version
  [ "$status" -eq 0 ] || echo "$output"
  [ "$status" -eq 0 ]
  "$py" - "$H/spy" "$REPO_ROOT" <<'PY'
import json, sys
sys.path.insert(0, sys.argv[2])
from agent_sandbox.launch import mounted
check, launch = (mounted.read(sys.argv[1] + "/" + x) for x in ("check", "launch"))
assert launch.pop("declined") == []  # a link's no, at the review of this launch: --check asks nobody
launch["role"][3:] = check["role"][3:] = []  # the component, and how to type the line: for what is made
given = [json.loads(x["given"].pop()) for x in (check, launch)]
assert len(launch) == 10 and launch["agent"][0] and launch["binds"] is not None
for name in {*check, *launch}:
    assert check.get(name) == launch.get(name), (name, check.get(name), launch.get(name))
conda = [x[6].pop("conda") for x in given]  # of the reach
assert conda[0] == conda[1] or conda[0][-1] is False, conda  # looked for by --check whatever is in play: this one is in none
assert [x.pop() for x in given] == [False, True]  # the last: is it the role's own session
assert given[0] == given[1], given
PY
}

policy() { # LINES -- the project's file, approved
  printf '%b' "$1" >"$PROJ/.agent-sandbox"
  mkdir -p "$H/home/.config/agent-sandbox/trust"
  sha256sum -- "$PROJ/.agent-sandbox" | cut -d' ' -f1 >"$H/home/.config/agent-sandbox/trust/$(printf '%s' "$PROJ" | sha256sum | cut -d' ' -f1)"
}

@test "with no file, under each preset, and with a locale of the caller's" {
  same --
  same LC_ALL=C AGENT_SANDBOX_PRESET=isolated --
  same AGENT_SANDBOX_PRESET=inherit AGENT_SANDBOX_OVERLAY=off -- --role r
  same -- --preset native
}

@test "with what the file says of the role: its places, what is hidden, its network, its variables" {
  mkdir -p "$H/home/d"
  policy '[connect]\n~/d/ = read-only\ngh = own\n./x/ = own run-scoped\n[connect:r]\nskills = copy sandbox:@b\n[claude]\nhide = one /two\n[net]\nretrieve-only = on\ngit = fetch\n[allow]\na.example\n[deny]\nb.example\n[env]\nFOO\n[gpu]\nmode = off\n'
  same FOO=1 -- --role r
  [ "$(grep -c 'hide: ignoring "/two"' <<<"$CHECKED")" -eq 1 ]
  same AGENT_SANDBOX_BRIEFING=off AGENT_SANDBOX_NET=open -- --role r --connect './y/ = own'
}

@test "with an account, and with what the profile's own script lists" {
  mkdir -p "$H/home/.local/state/agent-sandbox/claude/accounts/work" "$H/home/more"
  : >"$H/home/.local/state/agent-sandbox/claude/accounts/work/.credentials.json"
  same -- --account work
  cp -r "$REPO_ROOT/profiles" "$H/profiles"
  cat >>"$H/profiles/claude/profile.sh" <<'SH'
profile_config_binds+=("$HOME/more")
profile_ro_binds+=("$HOME/more"$'\t'"$HOME/there")
profile_env_set+=("A=b c")
profile_env_pass+=(P)
profile_env_refuse+=(Q)
SH
  same AGENT_SANDBOX_PROFILE_DIR="$H/profiles" P=1 Q=2 --
}

@test "the last line is not that a launch would apply it, where the launch asks for a review of the file first or has no text to start with" {
  local why
  policy '[briefing:r]\nstart = go.md\n'
  mkdir -p "$PROJ/.asb/roles" && echo role >"$PROJ/.asb/roles/r.md"
  run_engine -- asb --trust --yes
  run_engine -- asb --role r --check claude
  why="role 'r' starts with the text of 'go.md' ([briefing] start), which does not exist."
  [[ "$output" == *"  $why"*"check: a launch would be refused, by what is said above"* ]]
  run_engine -- asb --role r claude --version
  [ "$status" -eq 1 ]
  [[ "$output" == *"$why"* ]]
  echo go >"$PROJ/go.md"
  run_engine -- asb --role r --check claude
  [[ "$output" == *"check: a launch would apply the above"* ]]
  run_engine -- asb --role r claude --version
  [ "$status" -eq 0 ]
  echo '# more' >>"$PROJ/.agent-sandbox"
  run_engine -- asb --role r --check claude
  [ "$status" -eq 0 ]
  [[ "$output" == *"check: a launch would ask about what is said above first, and is refused where nobody can answer"* ]]
  run_engine -- asb --role r claude --version
  [ "$status" -eq 1 ]
}
