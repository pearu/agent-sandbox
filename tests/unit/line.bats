#!/usr/bin/env bats
# Every line of asb begins with one question to its Python (agent_sandbox/entry.py, #504, Stage 5a), and goes on by the answer: what the engine does with one that is whole, for each kind of
# line, and that with none, or one that is not whole, it does nothing. What a line says: tests/python/test_line.py; what is asked and answered: tests/python/test_entry.py.

setup() {
  load "$BATS_TEST_DIRNAME/../helpers/common"
  make_harness
  PROJ="$(cd "$H/proj" && pwd -P)"
  S="$H/home/.local/state/agent-sandbox/claude/${PROJ//[^A-Za-z0-9-]/-}"
  mkdir -p "$H/home/.claude/skills"
  OWN="skills/own/$(printf '%s' "${H#/}/home/.claude/skills" | tr / _)" # where a role's own skills are, in its store
  printf '[connect:*]\nskills = own\n' >"$PROJ/.agent-sandbox"
  run_engine -- asb --trust --yes
}

teardown() {
  rm -f "$H/hold" 2>/dev/null
  local p
  for p in "${BG[@]}"; do wait "$p" 2>/dev/null || :; done
}
BG=()

# roles -- a and b run; c and default are stopped. Each has a skill of its own.
roles() {
  local r
  for r in c default; do run_engine -- asb --role "$r" claude --version; done
  for r in a b; do
    engine_bg -- asb --role "$r" claude --version
    BG+=("$BG_PID")
  done
  for r in a b c default; do
    mkdir -p "$S/$r/$OWN"
    echo "$r" >"$S/$r/$OWN/MINE"
  done
  cp -a "$S/c" "$H/c"
}

# as_it_was -- a and b run, every role has its skill, the approval stands, and nothing was started or joined
as_it_was() {
  local r
  [ -e "$S/a/keeper/id" ] && [ -e "$S/b/keeper/id" ]
  for r in a b c default; do [ "$(cat "$S/$r/$OWN/MINE")" = "$r" ]; done
  [ -n "$(ls "$H/home/.config/agent-sandbox/trust")" ]
  [ ! -s "$H/argv" ] && [ ! -s "$H/join" ]
}

# answers CODE -- the question of a line is answered by CODE in place of the package, on fd 3; `real FILE` in it asks the package, whose answer goes to FILE
answers() {
  local py="$H/home/.local/share/agent-sandbox/python-env/current/env/bin/python3"
  # shellcheck disable=SC2016 # the stub's own
  printf '#!/bin/bash\nreal() { %q -I -S "${words[@]}" 3>"$1"; }\nwords=("$@")\n[[ "$2" == line ]] || exec %q -I -S "$@"\n%s\n' "$py" "$py" "$1" >"$H/py-stub"
  chmod +x "$H/py-stub"
  # shellcheck disable=SC2034 # read by engine_cmd (common.bash)
  AGENT_SANDBOX_TEST_PYTHON="$H/py-stub"
}

NONE="asb's Python could not read this line, or what .agent-sandbox says (above: why). Nothing is run."
KINDS=("claude --version" "--role a claude --version" "claude agents" "--role a claude stop x" "--profile claude --exec true" "--preset none claude --version" "--agent claude" "--resume claude" "--role a --status claude" "--status"
  "--role a --shutdown claude" "--shutdown" "--role c --delete claude" "--delete" "--role c --reset skills claude" "--reset skills" "--check" "--check claude" "--trust" "--trust --yes" "--roles a" "--role c --summarize claude"
  "--role c --serve claude" "--setup-remote hosta" "--list" "--help" "--version" "--set-default-agent claude" "--apply [allow] a.example" "--init roles --no-env")

@test "with no answer, whatever kind of line it is, nothing is done: a program that fails or is killed, one that says nothing, and an answer whose end is missing" {
  local how line n
  roles
  printf '# more\n' >>"$PROJ/.agent-sandbox" # what --trust --yes would approve
  cp -r "$H/home/.config" "$H/config"
  # shellcheck disable=SC2016 # the stub's own
  for how in 'exit 1' 'exit 0' 'kill -9 $$' 'real "$H/whole" >/dev/null 2>&1; head -n -3 "$H/whole" >&3' 'real "$H/whole" >/dev/null 2>&1; [[ "$(cat "$H/whole")" == .ended ]] || cat "$H/whole" >&3; exit 1'; do
    n=0
    for line in "${KINDS[@]}"; do
      # a verb that is done where the line is read has said so before it began: it is not to be begun
      [[ "$how" != real* || ! "$line" =~ --(list|help|version|set-default-agent|apply|init|trust) || "$line" == *claude\ --version ]] || continue
      answers "H='$H'; $how"
      # shellcheck disable=SC2086 # the words, split
      run_engine -- asb $line </dev/null
      [[ "$status" -eq 1 && "$output" == *"$NONE" ]] || {
        echo "# asb $line, by <$how>: $status: $output"
        return 1
      }
      as_it_was
      diff -r "$H/home/.config" "$H/config"
      n=$((n + 1))
    done
    ((n >= 21))
  done
}

@test "an answer that is cut anywhere, that names what is no variable of the engine's, or that has more behind its end, is none" {
  local n at k
  answers "real '$H/whole'; cat '$H/whole' >&3"
  run_engine -- asb --role c claude --version </dev/null
  [ "$status" -eq 0 ]
  [ -s "$H/argv" ]
  n=$(wc -l <"$H/whole")
  at=$(grep -nx '.own' "$H/whole" | head -1 | cut -d: -f1)
  ((at > 60 && n > at)) # the records of the line, of who runs, of what its sandbox may reach and of the file, before the profile's own
  for ((k = 0; k < n; k++)); do
    # after every third record before the profile's own; in the middle of some; here and there in the profile's own; and at the end
    ((k < at && (k % 9 == 0 || k % 40 == 1) || k % 60 == 0 || k > n - 5)) || continue
    answers "head -n $k '$H/whole' >&3"
    run_engine -- asb --role c claude --version </dev/null
    [[ "$status" -eq 1 && "$output" == *"$NONE" && ! -s "$H/argv" ]] || {
      echo "# after $k of $n: $status: $output"
      return 1
    }
  done
  answers "printf '.closed\n.\n.\n' >&3" # one that says that it is whole, and nothing else
  run_engine -- asb --role c claude --version </dev/null
  [[ "$status" -eq 1 && "$output" == *"$NONE" && ! -s "$H/argv" ]]
  for k in 's/^[.]_line_own$/.PATH/' 's/^[.]_line_own$/.engine/' 's/^[.]_lf_sha$/._line_open/' 's/^[.]_acct_dir$/.profile_base/' 's/^[.]_df_role_globs$/._df_other/' 's/^[.]CONDA_SHLVL$/.PATH/' 's/^[.]_knob_net$/._knob_other/' 's/^[.]_context_path$/._context_as/' 's/^[.]=profile_command$/.=profile_bin/' 's/^[.]=profile_command$/.=engine/' \
    's/^[.]_connect_mode$/._connect_host/' 's/^[.]_connect_scope$/._role/' '/^[.]key$/ { n; s/.*/./ }' '1 s/^/.of\n._connect_mode\n.own\n/' \
    '0,/^[.]_connect_mode$/ s/^[.]_connect_mode$/._connect_scope/' '/^[.]_connect_mode$/ { n; s/.*/./ }' \
    '1 s/^.*$/.play/' '1 s/^.*$/.purpose/' '$ s/$/\n.set\n._do_trust\n.1/'; do
    answers "sed '$k' '$H/whole' >&3"
    run_engine -- asb --role c claude --version </dev/null
    [[ "$status" -eq 1 && "$output" == *"$NONE" && ! -s "$H/argv" ]] || {
      echo "# by $k: $status: $output"
      return 1
    }
  done
}

# at_ctrl_c CODE -- asb --version, done by CODE in place of the package, at a terminal where Ctrl-C is typed once it says `ready`: what is seen, and how asb ended. A bash that has started a child and has not come to its
# wait for it yet ends of a Ctrl-C at once, whatever the child does with it. So `ready`, in CODE, says it once each process above, up to the one that leads the terminal's session, sleeps; and Ctrl-C is typed once the whole
# line is seen, as a terminal throws away what it has not handed on yet. One that never sleeps is said after 20 s, and the verb ends: nothing else would end the test
at_ctrl_c() {
  # shellcheck disable=SC2016 # the stub's own
  local ready='ready() { local p=$PPID up st sid; while :; do until read -r _ _ st up _ sid _ <"/proc/$p/stat" && [[ "$st" == S ]]; do ((SECONDS < 20)) || { echo "$p never waits"; exit 1; }; done; [[ "$p" != "$sid" ]] || break; p=$up; done; echo ready; }'
  answers "echo .ended >&3; exec 3>&-; $ready; $1"
  ctrl_c_at $'ready\r\n' --version
}

# ctrl_c_at TEXT WORDS... -- asb WORDS in the project, at a terminal where Ctrl-C is typed once it says TEXT: what is seen, and how asb ended
ctrl_c_at() {
  AGENT_SANDBOX_KCOV="" engine_cmd "$H/bin/asb" # not traced: kcov, the launch's parent, ends 255 for one that a signal ended, and how asb ends is what is asked here
  run env AT="$1" PROJ="$PROJ" python3 - "${ENGINE_CMD[@]}" "${@:2}" <<'PY'
import os, pty, signal, sys
at = os.environ["AT"].encode()
pid, fd = pty.fork()
if not pid:
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    os.chdir(os.environ["PROJ"])
    os.execvpe("env", ["env", *sys.argv[1:]], {"HOME": os.environ["H"] + "/home", "PATH": os.environ["H"] + "/bin:/usr/bin:/bin"})
seen = b""
while True:
    try:
        new = os.read(fd, 999)
    except OSError:
        break
    if at in seen + new and at not in seen:
        os.write(fd, b"\x03")
    seen += new
    if not new:
        break
print(seen.decode().replace("\r", "").replace("^C", ""), "ended", os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1]))
PY
}

@test "a launch at a terminal asks about the file where the line is read, and goes by what it then is; a Ctrl-C at the question ends asb with nothing recorded" {
  command -v script >/dev/null || skip "script(1) is not on PATH: no terminal to test the review on"
  printf '[allow]\nmore.example\n' >>"$PROJ/.agent-sandbox"
  cp -r "$H/home/.config" "$H/config"
  run_engine_tty 'n\n' -- asb claude --version
  [[ "$status" -eq 1 && "$output" == *"approve this .agent-sandbox for $PROJ? [y/N] "*"changed since you approved it"* && ! -s "$H/argv" ]]
  ctrl_c_at "[y/N] " claude --version
  [[ "$output" == *"approve this .agent-sandbox for $PROJ? [y/N] "*" ended -2" && "$output" != *Traceback* && "$output" != *"approved."* && ! -s "$H/argv" ]] || {
    echo "$status: $output"
    return 1
  }
  diff -r "$H/home/.config" "$H/config"
  run_engine_tty 'y\n' -- asb claude --version
  [[ "$status" -eq 0 && "$output" == *"approved."*"session allowlist:"*"more.example"* && "$(grep -c 'approve this' <<<"$output")" -eq 1 && -s "$H/argv" ]]
}

@test "Ctrl-C while a verb is done where the line is read: one that tidies up ends as it means to, one that dies of it takes asb with it" {
  at_ctrl_c "trap 'sleep 0.3; echo tidied; exit 4' INT; ready; for ((i = 0; i < 100; i++)); do sleep 0.1; done" # wait-ok: a verb that takes its time, ended by the Ctrl-C
  [ "$output" = $'ready\ntidied\n ended 4' ]
  at_ctrl_c "ready; exec sleep 10" # wait-ok: the same
  [ "$output" = $'ready\n ended -2' ]
}

@test "the gate is closed until an answer opens it: nothing joins, starts or runs with no sandbox past one that was not played to its end" {
  local w
  mkdir -p "$H/eng"
  ln -s "$REPO_ROOT/profiles" "$H/eng/profiles"
  cp -r "$REPO_ROOT"/{agent_sandbox,components,models} "$H/eng/"
  sed 's/^  _line_open=1$/  :/' "$ENGINE" >"$H/eng/agent-sandbox" # an engine whose player does not get there, and says nothing of it
  chmod +x "$H/eng/agent-sandbox"
  run ! cmp -s "$ENGINE" "$H/eng/agent-sandbox"
  cp -r "$H/home/.config" "$H/config"
  for w in "--role c claude --version" "--preset none claude --version" "--profile claude --exec true" "--role c --delete claude" "--roles a" "--setup-remote hosta" "--check claude"; do
    # shellcheck disable=SC2086 # the words, split
    run_engine AGENT_SANDBOX_PROFILE_DIR="$REPO_ROOT/profiles" -- "$H/eng/agent-sandbox" $w </dev/null
    [[ "$status" -eq 1 && "$output" == *"asb has not read this line, nor what .agent-sandbox says, so nothing starts" && "$output" != *"stub-agent argv"* && ! -s "$H/argv" ]] || {
      echo "# asb $w: $status: $output"
      return 1
    }
    diff -r "$H/home/.config" "$H/config"
  done
}

@test "a verb of a role acts on the role that the line names, by whatever spelling and place, or does nothing: the roles that run are not touched" {
  local spelt env verb words where want i
  local -a line
  roles
  # the flag's words; the environment; whose line it is: c, default, or none, refused
  local -a spellings=("--role c||c" "--role=c||c" "--role a --role c||c" "--role a --role=c||c" "|c|c" "--role c|a|c" "||default" "--role=||" "--role=|a|" "--role c --role=||"
    "--role ''||" "--role ''|a|" "--role||") # with R1's, each that a line and the environment can have
  for spelt in "${spellings[@]}"; do
    IFS='|' read -r words env want <<<"$spelt"
    for verb in --status --shutdown "--reset skills" --delete; do
      for where in "$words $verb" "$verb $words"; do
        read -r -a line <<<"$where"
        for ((i = 0; i < ${#line[@]}; i++)); do [[ "${line[i]}" != "''" ]] || line[i]=""; done
        run_engine AGENT_SANDBOX_ROLE="$env" AGENT_SANDBOX_KEEPER_GRACE=0 -- asb "${line[@]}" </dev/null
        [ -e "$S/a/keeper/id" ] && [ -e "$S/b/keeper/id" ] && [ -e "$S/a/$OWN/MINE" ] && [ -e "$S/b/$OWN/MINE" ]
        [[ -n "$want" ]] || {
          [ "$status" -eq 2 ] && [[ "$output" == *"--role needs a name" ]]
          as_it_was
          continue
        }
        [ "$status" -eq 0 ]
        case "$verb" in
          --status) [[ "$output" == *"role '$want' of $PROJ: not running"* ]] ;;
          --shutdown) [[ "$output" == *"role '$want' is not running"* ]] ;;
          "--reset skills") [[ ! -e "$S/$want/$OWN/MINE" && -d "$S/$want" ]] ;;
          --delete) [ ! -e "$S/$want" ] ;;
        esac
        rm -rf "${S:?}/$want"
        cp -a "$H/c" "$S/$want"
        echo "$want" >"$S/$want/$OWN/MINE"
        as_it_was
      done
    done
  done
}

@test "-h or --help among asb's own words is the usage, whatever verb stands before it and whatever comes after, and nothing is done" {
  local line h
  roles
  run_engine -- asb --help
  local usage="$output"
  cmp <(printf '%s\n' "$usage") "$REPO_ROOT/agent_sandbox/cli/usage.txt"
  for h in -h --help; do
    for line in "--delete $h" "--role c --delete $h" "--delete $h --role=c" "--role a --shutdown $h" "--shutdown $h --role a" "--reset skills $h" "--trust $h" "--trust --yes $h" "--status $h" "--roles a $h" "--profile claude $h" "--apply $h" "--init $h" "--install $h" "--list $h" "--check $h claude"; do
      # shellcheck disable=SC2086 # the words, split
      run_engine -- asb $line </dev/null
      [ "$status" -eq 0 ]
      [ "$output" = "$usage" ]
      as_it_was
    done
  done
  run_engine -- asb claude --help # the agent's own, and where asb's is
  [[ "${JOINV[*]}" == *" --help" && "$output" == *"for the sandbox's flags (--allow, --ssh, --trust) run: asb --engine-help"* ]]
}

@test "a line that is refused reads no file, asks nothing and does nothing: two verbs, a word that a verb does not read, an empty value or command" {
  local line
  local -a words
  roles
  printf '[allow:+(a)]\nx\n' >"$PROJ/.agent-sandbox" # it gives no policy, which is not what is said
  for line in "--role c --shutdown --delete|--shutdown and --delete are two verbs" "--role c --delete claude x|'x' is nothing that --delete reads" "--trust --yes claude|'claude' is nothing that --trust reads" \
    "--role c --reset= claude|--reset needs a channel name or a declared path" "--nosuch|'--nosuch' is not an option of agent-sandbox" "--role a --delete --delete|--delete is given once"; do
    read -r -a words <<<"${line%%|*}"
    run_engine -- asb "${words[@]}" </dev/null
    [[ "$status" -eq 2 && "${#lines[@]}" -eq 1 && "$output" == "agent-sandbox: ${line#*|}"* ]]
    as_it_was
  done
  run_engine -- asb "" claude
  [[ "$status" -eq 2 && "$output" == *"the command is empty"* ]]
}

@test "--preset none beside a verb: the line is refused, and nothing is done" {
  local verb
  local -a v
  roles
  for verb in --status --shutdown --delete "--reset skills" --check --summarize --serve; do
    read -r -a v <<<"$verb"
    run_engine -- asb --role a --preset none "${v[@]}" claude </dev/null
    [[ "$status" -eq 2 && "${#lines[@]}" -eq 1 && "$output" == "agent-sandbox: --preset none runs the agent, or --exec's command, with no sandbox; it is not combined with ${v[0]}" ]]
    as_it_was
    run_engine -- asb --role c "${v[@]}" --preset=none claude </dev/null
    [[ "$status" -eq 2 && "${#lines[@]}" -eq 1 && "$output" == *"it is not combined with ${v[0]}" ]]
    as_it_was
  done
}

@test "the usage to a reader that has gone says nothing, and to a full disk one line" {
  engine_cmd
  local -a asb=(env -i HOME="$H/home" PATH="$H/bin:/usr/bin:/bin" "${ENGINE_CMD[@]}")
  run bash -c '"$@" --help 2>&1 >&3 3>&- | cat' _ "${asb[@]}" 3> >(:)
  [ -z "$output" ]
  if [[ -w /dev/full ]]; then
    run bash -c '"$@" --help 2>&1 >/dev/full' _ "${asb[@]}"
    [ "$status" -eq 1 ]
    [ "$output" = "agent-sandbox: not all of it could be written: No space left on device" ]
  fi
}

@test "--version of a checkout asks git for its commit alone" {
  mkdir -p "$H/checkout"
  cp -r "$REPO_ROOT"/{agent-sandbox,agent_sandbox,profiles,VERSION} "$H/checkout/"
  printf '#!/bin/sh\necho ran >>"%s"\ncat 2>/dev/null\n' "$H/ran" >"$H/program"
  chmod +x "$H/program"
  (
    cd "$H/checkout"
    export HOME="$H/home" GIT_CONFIG_NOSYSTEM=1
    git init -q .
    echo 'VERSION filter=f' >.gitattributes
    git add VERSION .gitattributes
    git -c user.name=t -c user.email=t@example.org commit -qm x
    git config core.fsmonitor "$H/program"
    git config filter.f.clean "$H/program"
    touch -d '2 days ago' VERSION
  )
  engine_cmd "$H/checkout/agent-sandbox"
  run env -i HOME="$H/home" PATH="$H/bin:/usr/bin:/bin" "${ENGINE_CMD[@]}" --version
  [ "$status" -eq 0 ]
  [ "$output" = "agent-sandbox $(cat "$REPO_ROOT/VERSION") ($(git -C "$H/checkout" rev-parse --short HEAD))" ]
  [ ! -e "$H/ran" ]
}
