#!/usr/bin/env bats
# asb's own Python environment (#504): the engine runs all of its Python there, isolated,
# never on the host's python3, and checks the environment at its start. install.sh builds
# it (tests/unit/installer.bats); the harness's fake home has one that points at the
# development Python (tests/helpers/python-env.bash). Here: the engine's three refusals,
# the invocations that do not check, the start-failure probe, the isolation, that nothing
# names python3 any more, that the environment is never bound into a sandbox, and the
# package's skeleton.

setup() {
  load "$BATS_TEST_DIRNAME/../helpers/common"
  make_harness
  PE="$H/home/.local/share/agent-sandbox/python-env"
}

# fake_env VERSION [no-python|no-stdlib|no-start] -- python-env/current names slot a,
# whose env/ is a made-up prefix of Python VERSION (a record that says so, a bin/python3,
# lib/pythonX.Y/os.py), broken as asked; no-start: its python3 cannot start.
fake_env() {
  local v=$1 mm
  mm="${v%.*}"
  rm -rf "$PE"
  mkdir -p "$PE/a/env/bin" "$PE/a/env/lib/python$mm"
  printf 'python %s\n' "$v" >"$PE/a/record"
  : >"$PE/a/env/lib/python$mm/os.py"
  printf '#!/bin/sh\nexit 0\n' >"$PE/a/env/bin/python3"
  chmod +x "$PE/a/env/bin/python3"
  ln -s a "$PE/current"
  case "${2:-}" in
    no-python) rm -f "$PE/a/env/bin/python3" ;;
    no-stdlib) rm -rf "$PE/a/env/lib" ;;
    no-start) printf '#!/bin/sh\necho "Fatal Python error: init_fs_encoding: failed to get the Python codec of the filesystem encoding" >&2\nexit 1\n' >"$PE/a/env/bin/python3" ;;
  esac
}

# what a launch could have made or changed: the fake home, the session base, the project
snapshot() { find "$H/home" "$H/base" "$H/proj" -printf '%p %y %s %T@\n' | sort; }

# refused_cleanly -- the launch was refused (status 1) and changed nothing: no bwrap ran
# (no keeper, nothing joined), no file written; $BEFORE is snapshot's from before it.
refused_cleanly() {
  [ "$status" -eq 1 ]
  [ ! -s "$H/argv" ]
  [ ! -s "$H/join" ]
  [ "$(snapshot)" = "$BEFORE" ]
}

@test "the refusal for a missing environment: nothing at python-env/current; install.sh named; nothing started or changed" {
  rm -rf "$PE"
  BEFORE="$(snapshot)"
  run_engine -- asb claude --version
  refused_cleanly
  [ "${lines[0]}" = "agent-sandbox: asb's Python environment is missing: there is nothing at $PE/current. Run install.sh (from your agent-sandbox checkout; with --dev if that is how asb is installed), which builds it." ]
  [ "${#lines[@]}" -eq 1 ]
}

@test "the integrity refusal: a current that names no slot is not 'missing'; install.sh named; nothing started or changed" {
  rm -rf "$PE/a"
  ln -sfn b "$PE/current"
  BEFORE="$(snapshot)"
  run_engine -- asb claude --version
  refused_cleanly
  [ "$output" = "agent-sandbox: asb's Python environment fails its integrity check: $PE/current names b, which is not there. Run install.sh, which rebuilds it." ]
}

@test "the integrity refusal: no record, or one that does not say python X.Y.Z" {
  local rec
  for rec in "" "garbage" "python 3.13" "python3 3.13.1"; do
    fake_env 3.13.1
    if [[ -z "$rec" ]]; then rm -f "$PE/a/record"; else printf '%s\n' "$rec" >"$PE/a/record"; fi
    BEFORE="$(snapshot)"
    run_engine -- asb claude --version
    refused_cleanly
    [ "$output" = "agent-sandbox: asb's Python environment fails its integrity check: $PE/current/record does not say which Python it holds (python X.Y.Z). Run install.sh, which rebuilds it." ]
  done
}

@test "the integrity refusal: no interpreter, or no standard library" {
  fake_env 3.13.1 no-python
  BEFORE="$(snapshot)"
  run_engine -- asb claude --version
  refused_cleanly
  [ "$output" = "agent-sandbox: asb's Python environment fails its integrity check: there is no executable $PE/current/env/bin/python3. Run install.sh, which rebuilds it." ]
  fake_env 3.13.1 no-stdlib
  BEFORE="$(snapshot)"
  run_engine -- asb claude --version
  refused_cleanly
  [ "$output" = "agent-sandbox: asb's Python environment fails its integrity check: its standard library is not at $PE/current/env/lib/python3.13. Run install.sh, which rebuilds it." ]
}

@test "the refusal for an older environment: both versions; install.sh named; nothing started or changed" {
  fake_env 3.12.9
  BEFORE="$(snapshot)"
  run_engine -- asb claude --version
  refused_cleanly
  [ "$output" = "agent-sandbox: asb's Python environment has Python 3.12.9, and this engine needs 3.13 or newer. Run install.sh, which builds a newer one." ]
  # a minor of two digits compares as a number: 3.9 is older, 3.100 is not
  fake_env 3.9.18
  run_engine -- asb claude --version
  [[ "$output" == *"has Python 3.9.18, and this engine needs 3.13 or newer"* ]]
  fake_env 3.100.0
  run_engine -- asb claude --version
  [[ "$output" != *"asb's Python environment"* ]]
  # the major counts first: 2.99 is older, 4.0 is not
  fake_env 2.99.0
  run_engine -- asb claude --version
  [[ "$output" == *"has Python 2.99.0, and this engine needs 3.13 or newer"* ]]
  fake_env 4.0.0
  run_engine -- asb claude --version
  [[ "$output" != *"asb's Python environment"* ]]
}

@test "the refusals' order: integrity before older, so older says only what it read" {
  fake_env 3.12.9 no-python
  run_engine -- asb claude --version
  [ "$status" -eq 1 ]
  [[ "$output" == *"fails its integrity check: there is no executable $PE/current/env/bin/python3"* ]]
  [[ "$output" != *"3.12.9"* ]]
  fake_env 3.12.9 no-stdlib
  run_engine -- asb claude --version
  [ "$status" -eq 1 ]
  [[ "$output" == *"fails its integrity check: its standard library is not at $PE/current/env/lib/python3.12"* ]]
  [[ "$output" != *"has Python 3.12.9"* ]]
}

@test "a current environment of Python 3.13 or newer passes, and the launch goes on" {
  fake_env 3.13.0
  # (the fake environment's python3 does not run: another does what it is asked)
  run_engine JOIN_EXIT=0 AGENT_SANDBOX_TEST_PYTHON="python3 -I" -- asb claude --version
  [ "$status" -eq 0 ]
  [[ "$output" != *"asb's Python environment"* ]]
  [ -s "$H/argv" ]
}

@test "the engine's own usage and version need no environment: --help, -h, --engine-help, --version" {
  rm -rf "$PE"
  run_engine -- asb --help
  [ "$status" -eq 0 ]
  [[ "$output" == "usage: asb "* ]]
  run_engine -- asb -h
  [ "$status" -eq 0 ]
  [[ "$output" == "usage: asb "* ]]
  run_engine -- asb --engine-help
  [ "$status" -eq 0 ]
  [[ "$output" == "usage: asb "* ]]
  run_engine -- asb --profile claude --engine-help
  [ "$status" -eq 0 ]
  [[ "$output" == "usage: asb "* ]]
  run_engine -- asb --version
  [ "$status" -eq 0 ]
  [[ "$output" != *"asb's Python environment"* ]]
}

@test "everything else checks first: a verb, a review, an agent's own --help (a launch), the --roles watcher" {
  rm -rf "$PE"
  local -a cmd
  for cmd in "--list" "--trust" "--check claude" "--profile claude --help" "--status claude"; do
    # shellcheck disable=SC2206 # the words, split
    cmd=($cmd)
    run_engine -- asb "${cmd[@]}"
    [ "$status" -eq 1 ]
    [[ "$output" == "agent-sandbox: asb's Python environment is missing: "* ]]
  done
  # the internal watcher --roles starts beside its tmux session: refused before it asks tmux
  printf '#!/bin/sh\necho "$*" >>"%s"\nexit 1\n' "$H/tmux-called" >"$H/bin/tmux-none"
  chmod +x "$H/bin/tmux-none"
  run env -i HOME="$H/home" PATH="$H/bin:/usr/bin:/bin" "$ENGINE" __roles-resets "$H/bin/tmux-none" sess "$H/proj" </dev/null
  [ "$status" -eq 1 ]
  [[ "$output" == "agent-sandbox: asb's Python environment is missing: "* ]]
  [ ! -e "$H/tmux-called" ]
}

@test "inside a sandbox there is no check: an asb there runs what it names" {
  rm -rf "$PE"
  # shellcheck disable=SC2016 # the inner bash's
  local inside='source "$1"; _as_pid1_bwrap() { return 0; }; agent_sandbox --profile claude --exec echo ran-inside'
  run env -i HOME="$H/home" PATH="$H/bin:/usr/bin:/bin" AGENT_SANDBOX=1 bash -c "$inside" _ "$ENGINE"
  [ "$status" -eq 0 ]
  [ "$output" = ran-inside ]
  # the marker alone is not "inside" (pid 1 not bubblewrap): the check runs
  # shellcheck disable=SC2016 # the inner bash's
  local marker='source "$1"; _as_pid1_bwrap() { return 1; }; agent_sandbox --profile claude --exec echo ran'
  run env -i HOME="$H/home" PATH="$H/bin:/usr/bin:/bin" AGENT_SANDBOX=1 bash -c "$marker" _ "$ENGINE"
  [ "$status" -eq 1 ]
  [[ "$output" == "agent-sandbox: asb's Python environment is missing: "* ]]
}

# inside ARGS... -- asb ARGS in the project, as in a sandbox with no Python of asb's
inside() {
  # shellcheck disable=SC2016 # the inner bash's
  run env -i HOME="$H/home" PATH="$H/bin:/usr/bin:/bin" AGENT_SANDBOX=1 bash -c \
    'cd "$1" && source "$2" && _as_pid1_bwrap() { return 0; }; agent_sandbox "${@:3}"' _ "$H/proj" "$ENGINE" "$@"
}

@test "inside a sandbox without asb's Python: a named command and --exec run, saying the dot-file was not read; what needs it is the host's" {
  rm -rf "$PE"
  mkdir -p "$H/proj"
  printf '#!/bin/sh\necho "agent: $*"\n' >"$H/bin/claude"
  chmod +x "$H/bin/claude"
  local note="agent-sandbox: note: .agent-sandbox is not read here: asb's Python environment is the host's, and is not inside a sandbox" w
  inside claude -p hello
  [ "$status" -eq 0 ]
  [ "$output" = "agent: -p hello" ] # no file: nothing to say
  printf '[agent]\ncommand = claude\neffort = high\n' >"$H/proj/.agent-sandbox"
  inside claude -p hello
  [ "$status" -eq 0 ]
  [ "$output" = "$note"$'\n'"agent: -p hello" ]
  inside --preset none claude x
  [ "$output" = "$note"$'\n'"agent: x" ]
  inside --profile claude --exec echo ran
  [ "$status" -eq 0 ]
  [ "$output" = "$note"$'\nran' ]
  # the version asb installed, as a launch runs it, before PATH's
  local inst="$H/home/.local/state/agent-sandbox/claude/install"
  mkdir -p "$inst/9.9.9"
  printf '#!/bin/sh\necho "installed: $*"\n' >"$inst/9.9.9/claude"
  chmod +x "$inst/9.9.9/claude"
  ln -sfn 9.9.9 "$inst/current"
  inside claude x
  [ "$output" = "$note"$'\n'"installed: x" ]
  # the agent is the file's to name; the rest reads the file, or a role's stores
  for w in "" "--check" "--trust" "--check claude" "--resume claude" "--profile claude --status" "--profile claude --shutdown" "--role r --serve claude"; do
    # shellcheck disable=SC2086 # the words, split
    inside $w
    [ "$status" -eq 1 ]
    [ "$output" = "agent-sandbox: asb's Python environment is the host's, and is not inside a sandbox: what needs it runs on the host" ]
  done
}

@test "inside a sandbox --list and --list-all refuse, saying they run on the host" {
  rm -rf "$PE"
  local w
  for w in --list --list-all; do
    # shellcheck disable=SC2016 # the inner bash's
    run env -i HOME="$H/home" PATH="$H/bin:/usr/bin:/bin" AGENT_SANDBOX=1 \
      bash -c 'source "$1"; _as_pid1_bwrap() { return 0; }; agent_sandbox "$2"' _ "$ENGINE" "$w"
    [ "$status" -eq 1 ]
    [ "$output" = "agent-sandbox: $w runs on the host: it reads the roles' stores, which are not inside a sandbox" ]
  done
}

@test "inside a sandbox, _as_python says the environment is the host's: never Run install.sh, and nothing started" {
  rm -rf "$PE"
  # shellcheck disable=SC2016 # the inner bash's
  run env -i HOME="$H/home" PATH="$H/bin:/usr/bin:/bin" AGENT_SANDBOX=1 \
    bash -c 'source "$1"; _as_pid1_bwrap() { return 0; }; _as_python -c "open(\"$2\", \"w\")"' _ "$ENGINE" "$H/ran"
  [ "$status" -eq 1 ]
  [ "$output" = "agent-sandbox: asb's Python environment is the host's, and is not inside a sandbox: what needs it runs on the host" ]
  [ ! -e "$H/ran" ]
}

@test "inside a sandbox where the environment is there (native binds the host's \$HOME), _as_python runs it" {
  # shellcheck disable=SC2016 # the inner bash's
  run env -i HOME="$H/home" PATH="$H/bin:/usr/bin:/bin" AGENT_SANDBOX=1 \
    bash -c 'source "$1"; _as_pid1_bwrap() { return 0; }; _as_python -c "print(\"ran\")"' _ "$ENGINE"
  [ "$status" -eq 0 ]
  [ "$output" = ran ]
}

@test "a Python that passes the check but cannot start is met at its first call: the integrity refusal, install.sh named" {
  fake_env 3.13.1 no-start
  unset AGENT_SANDBOX_TEST_PYTHON # the environment's own interpreter, not a coverage wrapper
  run_engine -- asb claude --version
  [ "$status" -ne 0 ]
  [[ "$output" == *"agent-sandbox: asb's Python environment fails its integrity check: $PE/current/env/bin/python3 does not start (Fatal Python error: init_fs_encoding: failed to get the Python codec of the filesystem encoding). Run install.sh, which rebuilds it."* ]]
}

@test "a Python run that fails for its own reasons is not taken for a broken environment" {
  # the joined command's status, through the stub join: 3
  run_engine JOIN_EXIT=3 -- asb claude --version
  [ "$status" -eq 3 ]
  [[ "$output" != *"asb's Python environment"* ]]
}

# hostile -- a PYTHONPATH, PYTHONSTARTUP and PYTHONHOME of an attacker's, a json.py and a
# sitecustomize.py in them and in the project (the working directory): each writes
# $H/pwned.NAME when it is imported or run.
hostile() {
  mkdir -p "$H/evil"
  local d n
  for d in "$H/evil" "$H/proj"; do
    for n in json sitecustomize usercustomize; do
      printf 'open(%q, "w").close()\n' "$H/pwned.$n.${d##*/}" >"$d/$n.py"
    done
  done
  printf 'open(%q, "w").close()\n' "$H/pwned.startup" >"$H/evil/startup.py"
}

@test "isolation: the engine's Python ignores PYTHONPATH, PYTHONSTARTUP, PYTHONHOME and a json.py in the working directory" {
  hostile
  unset AGENT_SANDBOX_TEST_PYTHON # the engine's own words, not a coverage wrapper's
  local -a evil=(PYTHONPATH="$H/evil" PYTHONSTARTUP="$H/evil/startup.py" PYTHONUSERBASE="$H/evil" PYTHONHOME="$H/evil" PYTHONINSPECT=)
  # an inline block that imports json, run from the project (--list), and profile.py,
  # which imports json (a seed-only config view)
  run_engine "${evil[@]}" -- asb --list
  [ "$status" -eq 0 ]
  run_engine "${evil[@]}" -- asb --connect 'config=seed-only native' claude --version
  [ "$status" -eq 0 ]
  run compgen -G "$H/pwned.*"
  [ "$output" = "" ]
}

@test "nothing in the engine, the profiles or the components runs python3 itself: all of it goes through _as_python" {
  # a command word python3 (or python3.N) in the engine's and the profiles' bash, outside
  # comments; components/seccomp is the installer's (run with the proxy environment's
  # Python) and check.sh's, not the engine's
  run grep -nE '(^|[;&|({]|\$\(|[[:space:]])python3(\.[0-9]+)?([[:space:]]|$)' \
    "$REPO_ROOT/agent-sandbox" "$REPO_ROOT"/profiles/*/*.sh
  local hits
  hits="$(printf '%s\n' "$output" | grep -vE '^[^:]+:[0-9]+:[[:space:]]*#' || true)"
  [ "$hits" = "" ]
  # no python3 shebang either: the components are run by _as_python, never executed
  run grep -lE '^#!.*python' "$REPO_ROOT"/components/*.py "$REPO_ROOT"/profiles/*/*.py
  [ "$output" = "" ]
}

@test "the environment is never bound into a sandbox, in any preset but native, which binds the host's \$HOME whole" {
  local p pe real
  pe="$H/home/.local/share/agent-sandbox/python-env"
  real="$(readlink -f "$pe/current/env")"
  for p in shared inherit isolated ""; do
    TEST_PRESET="$p" run_engine -- asb claude --version
    [ "$status" -eq 0 ]
    # neither the environment nor the prefix its env/ names, nor a directory above them
    run bound_over "$pe" "$real"
    [ "$output" = "" ]
  done
  # native, the named exception (parity with no sandbox): the environment is inside
  # through the bind of the host's $HOME, the engine's own copy with it -- and through
  # nothing else
  run_engine -- asb --preset native claude --version
  [ "$status" -eq 0 ]
  run bound_over "$pe" "$real"
  local l home=0
  for l in "${lines[@]}"; do
    if [ "$l" = "$H/home" ]; then
      home=1
      continue
    fi
    # else only what native binds of the host above the harness's own directory (its
    # /tmp), which a real home is not under
    [[ "$H/" == "${l%/}/"* ]]
  done
  [ "$home" -eq 1 ]
}

@test "the package: the environment's Python imports it by its path, and its self-check gives the Python and the version" {
  local py="$PE/current/env/bin/python3"
  run "$py" -I "$REPO_ROOT/agent_sandbox/__main__.py" self-check
  [ "$status" -eq 0 ]
  [ "${lines[0]}" = "$(cat "$PE/current/record")" ]
  [ "${lines[1]}" = "agent_sandbox $(cat "$REPO_ROOT/VERSION")" ]
  # 3.13 or newer
  run "$py" -I -c 'import sys; sys.exit(sys.version_info < (3, 13))'
  [ "$status" -eq 0 ]
  # not isolated: the self-check refuses
  run "$py" "$REPO_ROOT/agent_sandbox/__main__.py" self-check
  [ "$status" -eq 1 ]
  [ "$output" = "agent_sandbox: not run isolated (python -I)" ]
}

@test "the package imports the standard library only" {
  run "$PE/current/env/bin/python3" -I - "$REPO_ROOT/agent_sandbox" <<'PY'
import ast, os, sys
root, bad, n = sys.argv[1], [], 0
for d, _, files in os.walk(root):
    for f in files:
        if not f.endswith(".py"):
            continue
        path = os.path.join(d, f)
        for node in ast.walk(ast.parse(open(path).read(), path)):
            names = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                names = [node.module]
            for name in names:
                n += 1
                if name.split(".")[0] not in sys.stdlib_module_names:
                    bad.append(f"{path}: {name}")
print(n)
print("\n".join(bad))
PY
  [ "$status" -eq 0 ]
  [ "${lines[0]}" -gt 0 ]  # it read some
  [ "${#lines[@]}" -eq 1 ] # and none was outside the standard library
}
