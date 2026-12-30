#!/usr/bin/env bats
# A role's own copy-on-write layers with the real bwrap: mounted before anything of the
# role's runs (agent_sandbox/launch/layers.py), whole, and with nothing beside them. What
# a layer keeps and shows is in connect-paths.bats; the step's own rules are in
# tests/python/test_layers.py.
# shellcheck disable=SC2016 # the probe's variables expand inside

setup() {
  load "$BATS_TEST_DIRNAME/../helpers/common"
  load "$BATS_TEST_DIRNAME/../helpers/integration"
  require_bwrap
  make_integration <<'PROBE'
#!/usr/bin/env bash
bash -c "$1" >"$PWD/out/say" 2>&1
PROBE
  W="$(cd "$IWORK" && pwd -P)"
  mkdir -p "$W/out" "$W/d/in/ner" "$W/d/ro"
  for f in d/a d/in/b d/in/ner/c d/ro/e; do printf 'host\n' >"$W/$f"; done
  ENV=(AGENT_SANDBOX_NET=none XDG_STATE_HOME="$IHOME/.local/state")
}

# Whatever a test leaves of a sandbox is ended by its own number: one that waits for its
# layers would hold what reads this suite's output.
teardown() {
  local p
  for p in $(grep -ls -F " $W/" /proc/[0-9]*/mountinfo | tr -dc '0-9\n'); do kill -KILL "$p" 2>/dev/null; done
  return 0
}

# inside LINE... -- SCRIPT: SCRIPT's output in a launch with those lines is in $W/out/say
inside() {
  local -a lines=()
  while [[ "$1" != -- ]]; do lines+=(--connect "$1") && shift; done
  : >"$W/out/say"
  run_sandboxed "${ENV[@]}" -- "${lines[@]}" probe "$2"
}

# upper PATH -- the role's directory of the layer at the project's PATH
upper() {
  local s="$W/$1"
  s="${s//\//_}"
  echo "$IHOME"/.local/state/agent-sandbox/probe/*/default/@paths/upper/"${s#_}"
}

@test "a layer in a layer, and in them what each line gives; what no directory was there for is made in the role's layer" {
  local -a lines=('./d/ = copy-on-write' './d/in/ = copy-on-write' './d/in/ner/ = read-only' './d/ro/ = read-only' './d/new/own/ = own' './d/file = own')
  inside "${lines[@]}" -- 'cat d/a d/in/b d/in/ner/c d/ro/e | sort | uniq -c | tr -s " "
    for f in d/x d/in/x d/in/ner/x d/ro/x d/new/own/x d/file; do (echo role >"$f") 2>/dev/null && echo "wrote $f"; done'
  [ "$status" -eq 0 ]
  [ "$(cat "$W/out/say")" = " 4 host
wrote d/x
wrote d/in/x
wrote d/new/own/x
wrote d/file" ]
  [ "$(cat "$(upper d)/x")" = role ]
  [ "$(cat "$(upper d/in)/x")" = role ]
  [ -d "$(upper d)/new/own" ]
  [ "$(cd "$W/d" && find . | sort | tr '\n' ' ')" = ". ./a ./in ./in/b ./in/ner ./in/ner/c ./ro ./ro/e " ]
  inside "${lines[@]}" -- 'cat d/x d/in/x d/new/own/x d/file'
  [ "$(cat "$W/out/say")" = $'role\nrole\nrole\nrole' ]
}

@test "nothing of the role's runs before its layers are there: a program of its own that stands for the shell on its PATH finds them" {
  mkdir -p "$W/tools"
  inside './tools/ = own' './d/ = copy-on-write' -- 'echo role >d/a
    printf "#!/bin/sh\n[ -e out/first ] || { cat d/a; pwd; ls /run | grep layers; } >out/first 2>&1\nexec /bin/bash \"\$@\"\n" >tools/bash; chmod +x tools/bash'
  [ "$status" -eq 0 ]
  run_sandboxed "${ENV[@]}" PATH="$W/tools:$I/bin:/usr/bin:/bin" -- --connect './tools/ = own' --connect './d/ = copy-on-write' probe true
  [ "$status" -eq 0 ]
  [ "$(cat "$W/out/first")" = "role
$W" ]
}

@test "the project itself as a layer: the command stands in it, and no process of the sandbox has anything else of it" {
  inside 'project = copy-on-write' './out/ = read-write' -- 'cat d/a; echo role >d/a
    for p in /proc/[0-9]*; do readlink "$p/cwd" "$p/root"; done 2>/dev/null | sort -u
    (cd "/proc/2/cwd" && cat d/a)
    for f in /proc/[0-9]*/fd/*; do readlink "$f"; done 2>/dev/null | grep -e @project -e "/d$" -e "/work$"
    ls -d /run/agent-sandbox-l* 2>/dev/null; grep -c agent-sandbox-l /proc/self/mountinfo
    grep " - overlay " /proc/self/mountinfo | cut -d" " -f6'
  [ "$status" -eq 0 ]
  [ "$(cat "$W/out/say")" = "host
/
$W
role
0
rw,nosuid,nodev,relatime" ]
  [ "$(cat "$W/d/a")" = host ]
}

@test "a step that is killed, or ends with no word, leaves no sandbox that waits, and nothing has run in it" {
  inside './d/ = copy-on-write' -- 'cat d/a'
  # in the step's place, once the sandbox waits: what the search finds, and an end
  cat >"$I/ends" <<'STEP'
#!/bin/bash
[[ "$1" == */launch/layers.py ]] || exec "$PYREAL" -I -S "$@"
for _ in {1..500}; do
  grep -qls -F " $PLACE " /proc/[0-9]*/mountinfo && break
  sleep 0.01 # wait-ok: until the sandbox is there, polled
done
grep -ls -F " $PLACE " /proc/[0-9]*/mountinfo | wc -l >"$FOUND"
[[ "$HOW" == zero ]] || kill -KILL $$
STEP
  chmod +x "$I/ends"
  # shellcheck disable=SC2034 # read by engine_cmd, which hands it on in the place of a coverage wrapper too
  AGENT_SANDBOX_TEST_PYTHON="$I/ends"
  local how
  for how in kill zero; do
    rm -f "$I/found"
    : >"$W/out/say"
    run_sandboxed "${ENV[@]}" HOW="$how" PLACE="$W/d" FOUND="$I/found" \
      PYREAL="$(readlink -f "$IHOME/.local/share/agent-sandbox/python-env/current/env/bin/python3")" -- --connect './d/ = copy-on-write' probe 'echo ran'
    [ "$status" -ne 0 ]
    [ "$(cat "$I/found")" -ge 1 ] # the search finds one that waits
    run ! grep -qs -F " $W/d " /proc/[0-9]*/mountinfo
    [ ! -s "$W/out/say" ]
  done
}

@test "a role's directory of a layer that is a symbolic link refuses the launch, with nothing left of it" {
  inside './d/ = copy-on-write' -- 'cat d/a'
  local u
  u="$(upper d)"
  mv "$u" "$u.was" && mkdir "$W/elsewhere" && ln -s "$W/elsewhere" "$u"
  inside './d/ = copy-on-write' -- 'echo ran'
  [ "$status" -eq 1 ]
  [[ "$output" == *"connect: the store ~/.local/state/agent-sandbox/probe/"*" is a symbolic link, which asb never makes there: remove the link"* ]]
  [ ! -s "$W/out/say" ]
  [ -z "$(ls -A "$W/elsewhere")" ]
  [ -z "$(compgen -G "$IHOME/.local/state/agent-sandbox/probe/*/default/keeper")" ]
}

@test "a bwrap that could not run is said to be that, with the way back to the agent, for a launch with a layer too" {
  printf '#!/bin/sh\n[ "$1" != --version ] || exec %q --version\nexit 126\n' "$(command -v bwrap)" >"$I/bin/bwrap"
  chmod +x "$I/bin/bwrap"
  inside './d/ = copy-on-write' -- 'echo ran'
  [ "$status" -eq 126 ]
  [[ "$output" == *"to run it without the sandbox"* ]]
  [ ! -s "$W/out/say" ]
}
