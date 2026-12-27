#!/usr/bin/env bats
# asb --roles ROLE... [ENGINE FLAGS] (#317, #320, #355): one tmux session, named after
# the project directory, with a pane per role, five to a window -- the first role of
# each window on top, the others in a row below -- each running `asb --role ROLE` with
# the rest of the engine words. There is no command: each pane resolves its role's agent
# from the approved dot-file, and carries `--agent AGENT` only when the line named that
# role's agent. A stub `tmux` first on the harness's PATH dumps its argv, one token per
# line, to $TMUX_DUMP, and knows of no session, so these assert on the command the engine builds; the layout tmux makes
# of it was measured with tmux 3.4.
# shellcheck disable=SC2016 # ${SHELL:-bash} and #{@role} are the pane's and tmux's, not ours

setup() {
  load "$BATS_TEST_DIRNAME/../helpers/common"
  make_harness
  PROJ="$(cd "$H/proj" && pwd -P)"
  SELF="$(cd "$H/bin" && pwd -P)/asb"
  REC="$H/home/.config/agent-sandbox/trust/$(printf '%s' "$PROJ" | sha256sum | cut -d' ' -f1)"
  TM="$H/tmux"
  stub_tmux "$H/bin/tmux"
  # every role's agent, from the project's file, approved
  agents '[agent]' 'command = claude'
}

# agents LINE... -- the project's .agent-sandbox is these lines, approved.
agents() {
  printf '%s\n' "$@" >"$PROJ/.agent-sandbox"
  engine_cmd
  (cd "$PROJ" && printf 'y\n' | env -i HOME="$H/home" PATH="$H/bin:/usr/bin:/bin" "${ENGINE_CMD[@]}" --trust >/dev/null 2>&1)
  cmp -s "$REC.approved" "$PROJ/.agent-sandbox"
}

# two_profiles -- $H/profiles2: the claude profile and a stub `codex`, with a codex on
# PATH. CLEAR, when set, is the stub's [agent] clear; RESUME its [agent] resume, --last
# unless set (empty: none).
two_profiles() {
  mkdir -p "$H/profiles2/codex"
  ln -sfn "$REPO_ROOT/profiles/claude" "$H/profiles2/claude"
  printf 'profile_command=codex\n' >"$H/profiles2/codex/profile.sh"
  printf '[agent]\n' >"$H/profiles2/codex/agent-sandbox"
  [[ -z "${CLEAR:-}" ]] || printf 'clear = %s\n' "$CLEAR" >>"$H/profiles2/codex/agent-sandbox"
  [[ -z "${RESUME---last}" ]] || printf 'resume = %s\n' "${RESUME---last}" >>"$H/profiles2/codex/agent-sandbox"
  printf '#!/bin/sh\n' >"$H/bin/codex"
  chmod +x "$H/bin/codex"
  P2="AGENT_SANDBOX_PROFILE_DIR=$H/profiles2"
}

# stub_tmux PATH -- the stub tmux, at PATH.
stub_tmux() {
  mkdir -p "${1%/*}"
  cat >"$1" <<'STUB'
#!/usr/bin/env bash
set +x
if [[ "${1:-}" == has-session ]]; then
  printf '%s\n' "$@" >"${TMUX_DUMP:?}.has"
  exit 1
fi
if [[ "${1:-}" == attach-session ]]; then
  printf '%s\n' "$@" >"${TMUX_DUMP:?}.attach"
  exit
fi
: >"${TMUX_DUMP:?}"
printf '%s' "${LC_ALL-none}" >"$TMUX_DUMP.locale"
for a in "$@"; do printf '%s\n' "$a" >>"$TMUX_DUMP"; done
STUB
  chmod +x "$1"
}

# window LINE... -- the command a pane runs for those engine words.
window() {
  local l
  printf -v l '%q ' "$SELF" "$@"
  printf '%s; exec "${SHELL:-bash}"' "${l% }"
}

# The chain's pieces, as the stub dumps them. WINDOW_OPTS: what a window gets after it is
# made; titled ROLE: the pane's title and the @role its border shows; split ROLE WORDS...:
# a pane below, laid out again; tail_of NAME: the first window and its top pane selected.
WINDOW_OPTS=(";" set-option -w main-pane-height 50% ";" set-option -w pane-border-status top
  ";" set-option -w pane-border-format " #{@role} ")
titled() { printf '%s\n' ";" select-pane -T "$1" ";" set-option -p @role "$1"; }
split() {
  local r="$1"
  shift
  printf '%s\n' ";" split-window -c "$PROJ" bash -c "$(window --role "$r" "$@")" ";" select-layout main-horizontal
  titled "$r"
}
tail_of() { printf '%s\n' ";" select-window -t "=$1:^" ";" select-pane -t "=$1:^.{top}"; }

# same_argv -- the dump in $TM is exactly the array `want`, token by token.
same_argv() {
  local -a T
  mapfile -t T <"$TM"
  local i
  for i in "${!want[@]}"; do
    [ "${T[i]-<none>}" = "${want[i]}" ] || {
      echo "token $i: got '${T[i]-<none>}', want '${want[i]}'"
      return 1
    }
  done
  [ "${#T[@]}" -eq "${#want[@]}" ] || {
    echo "${#T[@]} tokens, want ${#want[@]}"
    return 1
  }
}

# pane_cmds -- PC: the command of every pane, in the order of the chain.
pane_cmds() {
  local -a T
  mapfile -t T <"$TM"
  PC=()
  local i
  for ((i = 2; i < ${#T[@]}; i++)); do
    [[ "${T[i - 2]}" == bash && "${T[i - 1]}" == -c ]] && PC+=("${T[i]}")
  done
  return 0
}

# run_pane CMD -- a pane's command, run as tmux would run it, but not at a terminal: the
# launch's argv in $H/argv and what it joined in JOINV, as run_engine sets them.
run_pane() {
  : >"$H/argv"
  : >"$H/join"
  run env -i HOME="$H/home" PATH="$H/bin:/usr/bin:/bin" USER=tester TERM=xterm LANG=C.UTF-8 \
    BWRAP_DUMP="$H/argv" JOIN_DUMP="$H/join" AGENT_SANDBOX_JOIN="$H/bin/join-stub.py" AGENT_SANDBOX_KEEPER_GRACE=0 \
    AGENT_SANDBOX_SESSION_BASE="$H/base" AGENT_SANDBOX_SECCOMP_DIR="$H/no-such-seccomp" \
    AGENT_SANDBOX_PRESET=shared SHELL=true bash -c "cd $(printf '%q' "$PROJ") && $1" </dev/null
  mapfile -t JOIN <"$H/join"
  JOINV=()
  local i
  for ((i = 0; i < ${#JOIN[@]}; i++)); do
    [[ "${JOIN[i]}" == -- ]] && JOINV=("${JOIN[@]:i+1}") && break
  done
  return 0
}

# a PATH with the system's commands but tmux: symlinks to /usr/bin and /bin, and $H/bin
no_tmux_path() {
  local f
  mkdir -p "$H/sys"
  for f in /usr/bin/* /bin/*; do
    [[ "${f##*/}" == tmux ]] || ln -sfn "$f" "$H/sys/${f##*/}"
  done
  rm -f "$H/bin/tmux"
  NOTMUX="$H/bin:$H/sys"
}

@test "--roles, one role: one pane, its border showing the role, in the project, running --role ROLE with the engine words before and after and no agent word; not at a terminal, detached and the attach line printed" {
  run_engine TMUX_DUMP="$TM" -- asb --verbose --roles planner-1 --allow pypi.org
  [ "$status" -eq 0 ]
  local -a want=(
    new-session -d -s proj -n planner-1 -c "$PROJ" bash -c "$(window --role planner-1 --verbose --allow pypi.org)"
    "${WINDOW_OPTS[@]}"
  )
  mapfile -t -O "${#want[@]}" want < <(titled planner-1 && tail_of proj)
  same_argv
  [[ "$output" == *"tmux session 'proj': a pane per role (planner-1). To attach to it: tmux attach -t proj"* ]]
  # the session is looked up by its exact name: tmux matches a prefix otherwise
  [ "$(cat "$TM.has")" = $'has-session\n-t\n=proj' ]
  [ ! -s "$H/argv" ] # nothing launched from here
  # the panes have the locale that asb was called in, where asb's own Python has another
  run_engine TMUX_DUMP="$TM" LANG=C -- asb --roles planner-1
  [ "$(cat "$TM.locale")" = none ]
  run_engine TMUX_DUMP="$TM" LC_ALL=et_EE.ISO-8859-1 -- asb --roles planner-1
  [ "$(cat "$TM.locale")" = et_EE.ISO-8859-1 ]
}

@test "--roles on a bubblewrap below 0.12.0: nothing is opened while a listed role would start a sandbox; roles all running are only joined, and open" {
  run_engine TMUX_DUMP="$TM" AGENT_SANDBOX_TEST_BWRAP_VERSION=0.11.1 -- asb --roles a b
  [ "$status" -eq 1 ]
  [[ "$output" == *"bubblewrap 0.11.1 ($H/bin/bwrap) is below 0.12.0"*"--roles: a b would start a sandbox; nothing was opened"* ]]
  [ ! -e "$TM" ] && [ ! -e "$TM.has" ]
  # role a running: only b is cold, and still nothing opens
  engine_bg -- asb --role a claude --version
  run_engine TMUX_DUMP="$TM" AGENT_SANDBOX_TEST_BWRAP_VERSION=0.11.1 -- asb --roles a b
  [ "$status" -eq 1 ]
  [[ "$output" == *"--roles: b would start a sandbox; nothing was opened"* ]]
  [ ! -e "$TM" ]
  # every listed role running: the panes join, so it opens
  run_engine TMUX_DUMP="$TM" AGENT_SANDBOX_TEST_BWRAP_VERSION=0.11.1 -- asb --roles a
  [ "$status" -eq 0 ]
  [[ "$output" != *"below 0.12.0"* ]]
  [ -s "$TM" ]
  release_bg
}

@test "--roles, six roles: the sixth starts a second window, named by it and laid out the same way" {
  run_engine TMUX_DUMP="$TM" -- asb --roles r1 r2 r3 r4 r5 r6
  [ "$status" -eq 0 ]
  local -a want=(
    new-session -d -s proj -n r1 -c "$PROJ" bash -c "$(window --role r1)"
    "${WINDOW_OPTS[@]}"
  )
  mapfile -t -O "${#want[@]}" want < <(
    titled r1
    for r in r2 r3 r4 r5; do split "$r"; done
    printf '%s\n' ";" new-window -n r6 -c "$PROJ" bash -c "$(window --role r6)" "${WINDOW_OPTS[@]}"
    titled r6
    tail_of proj
  )
  same_argv
  # eleven roles: three windows, named by the first, sixth and eleventh
  run_engine TMUX_DUMP="$TM" -- asb --roles r1 r2 r3 r4 r5 r6 r7 r8 r9 r10 r11
  [ "$status" -eq 0 ]
  mapfile -t T <"$TM"
  local -a names=()
  local i
  for i in "${!T[@]}"; do
    [[ "${T[i]}" == new-window ]] && names+=("${T[i + 2]}")
  done
  [ "${names[*]}" = "r6 r11" ] && [ "${T[5]}" = r1 ]
  [ "$(grep -cx split-window "$TM")" -eq 8 ]
}

@test "--roles: the roles end at the first word that starts with -; --resume, --serve and the other engine words reach every pane, before or after the roles" {
  run_engine TMUX_DUMP="$TM" -- asb --roles a b
  [ "$status" -eq 0 ]
  pane_cmds
  [ "${#PC[@]}" -eq 2 ] && [ "${PC[0]}" = "$(window --role a)" ] && [ "${PC[1]}" = "$(window --role b)" ]
  # every pane takes --resume itself; the line opening them adds no resume words
  run_engine TMUX_DUMP="$TM" -- asb --allow pypi.org --roles a b --resume
  [ "$status" -eq 0 ]
  pane_cmds
  [ "${PC[0]}" = "$(window --role a --allow pypi.org --resume)" ]
  [ "${PC[1]}" = "$(window --role b --allow pypi.org --resume)" ]
  run ! grep -qF -- --continue "$TM"
  # a served role in a pane: --serve is one of the words, and needs no --role here
  run_engine TMUX_DUMP="$TM" -- asb --roles a b --serve
  [ "$status" -eq 0 ]
  pane_cmds
  [ "${PC[0]}" = "$(window --role a --serve)" ] && [ "${PC[1]}" = "$(window --role b --serve)" ]
}

@test "--roles takes no command: a command or agent arguments after the engine words are refused, and a role word naming a profile is a misread agent (#355)" {
  run_engine TMUX_DUMP="$TM" -- asb --roles a b --resume claude --model x
  [ "$status" -eq 2 ]
  [[ "$output" == *"--roles takes no command: name the agents with --agent or [agent:<glob>] command; native arguments go in command =, or asb --role ROLE CMD ARGS"* ]]
  run_engine TMUX_DUMP="$TM" -- asb --roles a --allow x.org nosuch
  [ "$status" -eq 2 ]
  [[ "$output" == *"--roles takes no command"* ]]
  run_engine TMUX_DUMP="$TM" -- asb --roles a b claude
  [ "$status" -eq 2 ]
  [[ "$output" == *"'claude' names an agent, not a role: --agent claude, or [agent:<glob>] command"* ]]
  run_engine TMUX_DUMP="$TM" -- asb --roles a "$H/bin/claude"
  [ "$status" -eq 2 ]
  [[ "$output" == *"names an agent, not a role"* ]]
  run_engine TMUX_DUMP="$TM" -- asb --roles a --profile claude
  [ "$status" -eq 2 ]
  [[ "$output" == *"--roles takes no --profile: each role's agent names its profile"* ]]
  [ ! -e "$TM" ] && [ ! -e "$TM.has" ]
}

@test "--roles: [agent:a] command = claude -x gives a's pane no agent word; the pane, run, resolves claude -x from the file and records where (#355)" {
  agents '[agent]' 'command = claude' '[agent:a]' 'command = claude -x' '[connect:b]'
  run_engine TMUX_DUMP="$TM" -- asb --roles a b
  [ "$status" -eq 0 ]
  pane_cmds
  [ "${PC[0]}" = "$(window --role a)" ] && [ "${PC[1]}" = "$(window --role b)" ]
  run_pane "${PC[0]}"
  [ "$status" -eq 0 ]
  [ "${JOINV[0]##*/}" = claude ] && [ "${JOINV[-1]}" = -x ] # after the briefing's own arguments
  local slug="${PROJ//[^A-Za-z0-9-]/-}"
  [ "$(cat "$H/home/.local/state/agent-sandbox/claude/$slug/a/agent")" = $'dotfile:[agent:a]\nclaude -x' ]
}

@test "--roles with [agent] effort: no pane carries an effort word; each pane, run, puts its own role's level before the agent's arguments" {
  agents '[agent]' 'command = claude' 'effort = medium' '[agent:a]' 'effort = high' '[connect:b]'
  run_engine TMUX_DUMP="$TM" -- asb --roles a b
  [ "$status" -eq 0 ]
  pane_cmds
  [ "${PC[0]}" = "$(window --role a)" ]
  [ "${PC[1]}" = "$(window --role b)" ]
  run_pane "${PC[0]}"
  [ "$status" -eq 0 ]
  [ "${JOINV[0]##*/}" = claude ]
  [ "${JOINV[*]: -2}" = "--effort high" ] # the pane has no arguments of its own
  [ "$(grep -c -x -- --effort < <(printf '%s\n' "${JOINV[@]}"))" -eq 1 ]
  run_pane "${PC[1]}"
  [ "$status" -eq 0 ]
  [ "${JOINV[0]##*/}" = claude ]
  [ "${JOINV[*]: -2}" = "--effort medium" ]
  [ "$(grep -c -x -- --effort < <(printf '%s\n' "${JOINV[@]}"))" -eq 1 ]
}

@test "[agent] auto-compact under an agent whose profile has no profile_auto_compact_args (#438): a role's launch says its value is not applied, once, and where it came from; --check says so" {
  two_profiles
  agents '[connect:*]' '[agent:r]' 'auto-compact = idle-off'
  run_engine "$P2" -- asb --role q codex --x
  [ "$status" -eq 0 ]
  [[ "$output" == *"role 'q': its auto-compact value off (the default for a role) is not applied: profile 'codex' has no way to give its agent one (profile_auto_compact_args)"* ]]
  [ "$(grep -c 'is not applied' <<<"$output")" -eq 1 ]
  [ "${JOINV[*]:1}" = "--x" ]
  run_engine "$P2" -- asb --role r codex --x
  [ "$status" -eq 0 ]
  [[ "$output" == *"role 'r': its auto-compact value idle-off (.agent-sandbox [agent:r]) is not applied: profile 'codex' has no way to give its agent one (profile_auto_compact_args)"* ]]
  run_engine "$P2" -- asb --check --role r codex
  [[ "$output" == *"  auto-compact: idle-off -- .agent-sandbox [agent:r]; NOT APPLIED: profile codex has no way to give its agent one (profile_auto_compact_args)"* ]]
  # a plain session: nothing to say
  run_engine "$P2" -- asb codex --x
  [ "$status" -eq 0 ]
  [[ "$output" != *"auto-compact"* ]]
  # claude's profile gives it
  run_engine "$P2" -- asb --role q claude
  [ "$status" -eq 0 ]
  [[ "$output" != *"is not applied"* ]]
}

@test "[agent] effort under an agent whose profile has no profile_effort_args: the launch says the level is not applied, and runs the agent without it" {
  two_profiles
  agents '[agent]' 'effort = high'
  run_engine "$P2" -- asb --role r codex --x
  [ "$status" -eq 0 ]
  [[ "$output" == *"role 'r': its effort level high (.agent-sandbox [agent]) is not applied: profile 'codex' has no way to give its agent one (profile_effort_args)"* ]]
  [ "$(grep -c 'effort level.*is not applied' <<<"$output")" -eq 1 ]
  [ "${JOINV[0]##*/}" = codex ]
  [ "${JOINV[*]:1}" = "--x" ]
  # --check says so too; claude's profile gives it
  run_engine "$P2" -- asb --check --role r codex
  [[ "$output" == *"  effort: high -- .agent-sandbox [agent]; NOT APPLIED: profile codex has no way to give its agent one (profile_effort_args)"* ]]
  run_engine "$P2" -- asb --role r claude
  [ "$status" -eq 0 ]
  [ "${JOINV[*]:1}" = "--effort high" ]
  [[ "$output" != *"is not applied"* ]]
}

@test "--roles --agent: the role's form reaches its pane alone, as a bare --agent; a bare one reaches every pane (#355)" {
  two_profiles
  run_engine TMUX_DUMP="$TM" "$P2" -- asb --roles a b --agent b=codex --resume
  [ "$status" -eq 0 ]
  pane_cmds
  [ "${PC[0]}" = "$(window --role a --resume)" ]
  [ "${PC[1]}" = "$(window --role b --agent codex --resume)" ]
  # a glob, the = form, and an exact role beating a bare form
  run_engine TMUX_DUMP="$TM" "$P2" -- asb --agent claude --roles a b1 b2 '--agent=b*=codex' --agent b2=claude
  [ "$status" -eq 0 ]
  pane_cmds
  [ "${PC[0]}" = "$(window --role a --agent claude)" ]
  [ "${PC[1]}" = "$(window --role b1 --agent codex)" ]
  [ "${PC[2]}" = "$(window --role b2 --agent claude)" ]
  # a bare --agent: every pane
  run_engine TMUX_DUMP="$TM" -- asb --roles a b --agent claude
  [ "$status" -eq 0 ]
  pane_cmds
  [ "${PC[0]}" = "$(window --role a --agent claude)" ] && [ "${PC[1]}" = "$(window --role b --agent claude)" ]
}

@test "--roles --account: the role's form reaches its pane alone, as a bare --account; a bare one every pane; the pane, run, binds the account; a file's account gives no pane a word (#355)" {
  local acc="$H/home/.local/state/agent-sandbox/claude/accounts"
  mkdir -p "$acc/x" "$acc/work"
  run_engine TMUX_DUMP="$TM" -- asb --roles a b --account b=x --resume
  [ "$status" -eq 0 ]
  pane_cmds
  [ "${PC[0]}" = "$(window --role a --resume)" ]
  [ "${PC[1]}" = "$(window --role b --account x --resume)" ]
  run_pane "${PC[1]}"
  [ "$status" -eq 0 ]
  # shellcheck disable=SC2034 # read by argv_has (common.bash)
  mapfile -t ARGV <"$H/argv"
  argv_has --bind "$acc/x" "$H/home/.claude"
  # a bare one, a glob, '-' and the = form, with --agent beside them
  run_engine TMUX_DUMP="$TM" -- asb --account work --roles a b1 b2 '--account=b*=-' --account b2=x --agent b1=claude
  [ "$status" -eq 0 ]
  pane_cmds
  [ "${PC[0]}" = "$(window --role a --account work)" ]
  [ "${PC[1]}" = "$(window --role b1 --agent claude --account -)" ]
  [ "${PC[2]}" = "$(window --role b2 --account x)" ]
  # a preset that binds no account's directory
  run_engine TMUX_DUMP="$TM.no" -- asb --roles a b --account b=x --preset native
  [ "$status" -eq 2 ]
  [[ "$output" == *"--roles: role 'b': the account 'x' (--account): --preset native binds no account's directory"* ]]
  [ ! -e "$TM.no" ]
  # the file's account: the pane resolves it itself
  agents '[agent]' 'command = claude' 'account = work'
  run_engine TMUX_DUMP="$TM" -- asb --roles a b
  [ "$status" -eq 0 ]
  pane_cmds
  [ "${PC[0]}" = "$(window --role a)" ] && [ "${PC[1]}" = "$(window --role b)" ]
}

@test "--roles with no role named, under agent-sandbox's conda root: the setup role's [conda] name is this project's environment there, not built until it is" {
  local root="$H/home/.local/share/agent-sandbox/conda" mm="$H/home/.local/share/agent-sandbox/micromamba/bin" env
  env="$root/envs/$(project_env_dir "$(cd "$H/proj" && pwd -P)")/dev"
  mkdir -p "$mm" "$env" "$root/envs/dev/conda-meta" # the old layout's, built: not this project's
  printf '#!/bin/sh\n' >"$mm/micromamba" && chmod +x "$mm/micromamba"
  agents '[agent]' 'command = claude' '[connect:supervisor]' '[connect:planner-1]' \
    '[conda:setup]' 'base = sandbox' 'name = dev' '[connect:setup]'
  run_engine TMUX_DUMP="$TM" -- asb --roles --resume
  [[ "$output" == *"--roles: the setup role has not built the environment at ~/.local/share/agent-sandbox/conda/envs/${env#"$root/envs/"} yet: running asb --role setup"* ]] || {
    printf '%s\n' "$output" | tail -5 >&3
    false
  }
  [ ! -e "$TM" ] && [ ! -e "$TM.has" ]
  mkdir "$env/conda-meta"
  run_engine TMUX_DUMP="$TM" -- asb --roles --resume
  [ "$status" -eq 0 ]
  pane_cmds
  [ "${PC[0]}" = "$(window --role supervisor --resume)" ]
}

@test "--roles with no role named: the project's supervisor, planners, implementers, reviewers and gate, in that order, numbered by number, no other role; a setup not run yet runs --role setup in this terminal instead" {
  local env="$H/env-own"
  mkdir -p "$env"
  agents '[agent]' 'command = claude' '[connect:implementer-*]' '[connect:planner-*]' \
    '[connect:gate]' '[connect:reviewer-1]' '[connect:planner-10]' '[connect:planner-2]' \
    '[connect:implementer-1]' '[connect:supervisor]' '[connect:extra]' \
    '[conda:setup]' "prefix = $env" '[connect:setup]'
  # the environment not built (its directory empty): this engine again, as --role setup
  # with the line's words, in this terminal; tmux never called (the harness has no
  # micromamba, so that launch stops at its conda check, which is the setup launch's own)
  run_engine TMUX_DUMP="$TM" -- asb --roles --resume
  [[ "$output" == *"--roles: the setup role has not built the environment at $env yet: running asb --role setup"*"role: setup (--role)"* ]] || {
    printf '%s\n' "$output" | tail -5 >&3
    false
  }
  [ ! -e "$TM" ] && [ ! -e "$TM.has" ]
  # the same line holds before and after the setup: the setup launch gets the --agent and
  # --account forms a pane for setup would get (a bare one, one for setup), not the
  # others' (hostb on #415)
  run_engine TMUX_DUMP="$TM" -- asb --roles --agent supervisor=claude --agent 'set*=claude' --resume
  [[ "$output" == *"running asb --role setup"*"role: setup (--role)"* ]] || {
    printf '%s\n' "$output" | tail -5 >&3
    false
  }
  [[ "$output" != *"matches no role of this launch"* ]]
  [ ! -e "$TM" ] && [ ! -e "$TM.has" ]
  # built (conda made conda-meta): the five groups, in order, numbered by number; neither
  # setup nor the other role, nor the globs
  mkdir "$env/conda-meta"
  run_engine TMUX_DUMP="$TM" -- asb --roles --resume
  [ "$status" -eq 0 ]
  pane_cmds
  [ "${#PC[@]}" -eq 6 ]
  [ "${PC[0]}" = "$(window --role supervisor --resume)" ]
  [ "${PC[1]}" = "$(window --role planner-2 --resume)" ]
  [ "${PC[2]}" = "$(window --role planner-10 --resume)" ]
  [ "${PC[3]}" = "$(window --role implementer-1 --resume)" ]
  [ "${PC[4]}" = "$(window --role reviewer-1 --resume)" ]
  [ "${PC[5]}" = "$(window --role gate --resume)" ]
  # and a form for setup alone on that line is not refused once setup has run: no pane
  # gets it, the supervisor's form reaches the supervisor's pane alone
  rm -f "$TM" "$TM.has"
  run_engine TMUX_DUMP="$TM" -- asb --roles --agent setup=claude --agent supervisor=claude --resume
  [ "$status" -eq 0 ] || {
    printf '%s\n' "$output" | tail -5 >&3
    false
  }
  pane_cmds
  [ "${PC[0]}" = "$(window --role supervisor --agent claude --resume)" ]
  [ "${PC[1]}" = "$(window --role planner-2 --resume)" ]
  # a setup role with no environment of its own ([conda:setup] commented out, as --init
  # writes it without --env): nothing to build, the five groups open
  rm -f "$TM" "$TM.has"
  agents '[agent]' 'command = claude' '[connect:supervisor]' '[connect:planner-1]' \
    '# [conda:setup]' '# prefix = ENVPATH' '[connect:setup]'
  run_engine TMUX_DUMP="$TM" -- asb --roles
  [ "$status" -eq 0 ]
  pane_cmds
  [ "${#PC[@]}" -eq 2 ]
  [ "${PC[0]}" = "$(window --role supervisor)" ] && [ "${PC[1]}" = "$(window --role planner-1)" ]
}

@test "--roles: refused with no role named and none in the file, a role twice, a bad name, twice, with --role, a verb, --exec, a review" {
  run_engine TMUX_DUMP="$TM" -- asb --roles --resume
  [ "$status" -eq 2 ]
  [[ "$output" == *"--roles: .agent-sandbox names no supervisor, planner, implementer, reviewer or gate role to open; name the roles: asb --roles ROLE... [ENGINE FLAGS]"* ]]
  [ ! -e "$TM" ]
  run_engine TMUX_DUMP="$TM" -- asb --roles a b a
  [ "$status" -eq 2 ]
  [[ "$output" == *"--roles: role 'a' is listed twice"* ]]
  run_engine TMUX_DUMP="$TM" -- asb --roles a 'b@x'
  [ "$status" -eq 2 ]
  [[ "$output" == *"--roles: 'b@x' is not a role name"* ]]
  run_engine TMUX_DUMP="$TM" -- asb --roles a --roles b
  [ "$status" -eq 2 ]
  [[ "$output" == *"--roles is given once"* ]]
  run_engine TMUX_DUMP="$TM" -- asb --role x --roles a
  [ "$status" -eq 2 ]
  [[ "$output" == *"not combined with --role"* ]]
  local w
  for w in --status --shutdown --delete "--reset skills" --list --list-all --check --trust "--init roles" "--apply [allow] x.org" "--setup-remote qq"; do
    # shellcheck disable=SC2086 # the words of each
    run_engine TMUX_DUMP="$TM" -- asb --roles a $w
    [ "$status" -eq 2 ] || {
      echo "$w: $status $output"
      false
    }
    [[ "$output" == *"--roles opens a session of role launches; it is not combined with --exec, a verb or a review"* ]]
  done
  run_engine TMUX_DUMP="$TM" -- asb --roles a --exec bash
  [ "$status" -eq 2 ]
  [[ "$output" == *"not combined with --exec"* ]]
  # --summarize (#314) refuses first, in its own words, naming --roles
  run_engine TMUX_DUMP="$TM" -- asb --roles a --summarize
  [ "$status" -eq 2 ]
  [[ "$output" == *"--summarize runs one turn in a stopped role's sandbox; it is not combined with --exec, --serve, --roles, a verb or a review"* ]]
  [ ! -e "$TM" ] && [ ! -e "$TM.has" ]
}

@test "--roles is refused inside a sandbox" {
  # Inside is pid 1 being bubblewrap (_as_inside_sandbox), which a unit test cannot
  # arrange; the engine is sourced and that one test answered yes.
  run env -i HOME="$H/home" PATH="$H/bin:/usr/bin:/bin" TMUX_DUMP="$TM" bash -c '
    cd "$1" && source "$2" && _as_inside_sandbox() { return 0; } && agent_sandbox --roles a
  ' _ "$PROJ" "$ENGINE" </dev/null
  [ "$status" -eq 2 ]
  [[ "$output" == *"--roles opens a tmux session on the host, and this is a sandbox"* ]]
  [ ! -e "$TM" ]
}

@test "--roles: no tmux on PATH nor in the tools env is refused, naming install.sh; the tools env's is used when the host has none" {
  no_tmux_path
  run_engine TMUX_DUMP="$TM" PATH="$NOTMUX" -- asb --roles a
  [ "$status" -eq 1 ]
  [[ "$output" == *"--roles opens its panes with tmux, and there is none: not on PATH, nor in the tools env. install.sh installs it there"* ]]
  [ ! -e "$TM" ]
  local tools="$H/home/.local/share/agent-sandbox/tools"
  stub_tmux "$tools/a/bin/tmux"
  ln -s a "$tools/current"
  run_engine TMUX_DUMP="$TM" PATH="$NOTMUX" -- asb --roles a
  [ "$status" -eq 0 ]
  mapfile -t T <"$TM"
  [ "${T[0]}" = new-session ] && [ "${T[10]}" = "$(window --role a)" ]
}

@test "--roles reviews an unapproved dot-file once, here, before the panes open; a pane's launch then starts without a review" {
  printf '[agent]\ncommand = claude\n[allow]\npypi.org\n' >"$PROJ/.agent-sandbox"
  # no terminal: refused, nothing opened (every pane would ask)
  run_engine TMUX_DUMP="$TM" -- asb --roles a b
  [ "$status" -eq 1 ]
  [[ "$output" == *"--roles: .agent-sandbox needs your review, and there is no terminal here to ask at: run asb --trust first"* ]]
  [ ! -e "$TM" ]
  run ! cmp -s "$REC.approved" "$PROJ/.agent-sandbox"
  # no at the terminal: nothing recorded, nothing opened
  run_engine_tty 'n\n' TMUX_DUMP="$TM" -- asb --roles a b
  [ "$status" -eq 1 ]
  [[ "$output" == *"not approved; --roles opens no panes."* ]]
  [ ! -e "$TM" ]
  run ! cmp -s "$REC.approved" "$PROJ/.agent-sandbox"
  # yes: one review for both panes, recorded as a launch records it
  run_engine_tty 'y\n' TMUX_DUMP="$TM" -- asb --roles a b
  [ "$status" -eq 0 ]
  [ "$(grep -c 'approve this .agent-sandbox' <<<"$output")" -eq 1 ]
  [[ "$output" == *"[allow]"*"pypi.org"*"approved."* ]]
  cmp -s "$REC.approved" "$PROJ/.agent-sandbox"
  [ ! -s "$H/argv" ] # nothing launched from here
  # a pane's command, at a terminal of its own: it launches, and asks nothing
  pane_cmds
  local line="${PC[1]%; exec*}"
  [ "$line" = "$(printf '%q ' "$SELF" --role b | sed 's/ $//')" ]
  : >"$H/argv"
  {
    printf 'cd %q && exec' "$PROJ"
    printf ' %q' env -i HOME="$H/home" PATH="$H/bin:/usr/bin:/bin" USER=tester TERM=xterm LANG=C.UTF-8 \
      BWRAP_DUMP="$H/argv" JOIN_DUMP="$H/join" AGENT_SANDBOX_JOIN="$H/bin/join-stub.py" AGENT_SANDBOX_KEEPER_GRACE=0 \
      AGENT_SANDBOX_SESSION_BASE="$H/base" AGENT_SANDBOX_SECCOMP_DIR="$H/no-such-seccomp" \
      AGENT_SANDBOX_PRESET=shared AGENT_SANDBOX_VERBOSE=on SHELL=true bash -c "${PC[1]}"
  } >"$H/win.sh"
  run bash -c 'printf "n\n" | script -qec "bash $1" /dev/null' _ "$H/win.sh"
  [ "$status" -eq 0 ]
  [[ "$output" != *"approve this"* ]]
  [[ "$output" == *"session allowlist: pypi.org"* ]] # under the approved file
  [ -s "$H/argv" ]
}

@test "--roles: a link asked about here and declined blocks nothing -- the panes open; a yes records it (#401, J)" {
  mkdir -p "$H/ext"
  ln -s "$H/ext" "$PROJ/x"
  printf '%s\t%s\t%s\t%s\t%s\n' "$PROJ/x" "$PROJ/x -> $H/ext" "$H/ext" dir read-write >"$REC.links.pending.r"
  run_engine_tty 'n\n' TMUX_DUMP="$TM" -- asb --roles a b
  [ "$status" -eq 0 ]
  [ "$(grep -c 'approve this link for' <<<"$output")" -eq 1 ]
  [[ "$output" == *"to be asked no more, declare it yourself in .agent-sandbox under [connect]: "*"/x = read-write outside:"*"/ext"* ]]
  [ -e "$TM" ] # the panes opened
  [ ! -e "$REC.links" ]
  rm -f "$TM"
  run_engine_tty 'y\n' TMUX_DUMP="$TM" -- asb --roles a b
  [ "$status" -eq 0 ]
  [ -e "$TM" ]
  grep -qF "$PROJ/x"$'\t' "$REC.links"
}

@test "--roles: the file approved here, then a link's record cannot be written: said with its path, no not approved, and the panes open (#487)" {
  printf '[agent]\ncommand = claude\n[allow]\npypi.org\n' >"$PROJ/.agent-sandbox" # changed since approved: reviewed here
  mkdir -p "$H/ext"
  ln -s "$H/ext" "$PROJ/x"
  printf '%s\t%s\t%s\t%s\t%s\n' "$PROJ/x" "$PROJ/x -> $H/ext" "$H/ext" dir read-write >"$REC.links.pending.r"
  mkdir "$REC.links.lock" # the record's lock cannot be opened
  run_engine_tty 'y\ny\n' TMUX_DUMP="$TM" -- asb --roles a b
  [ "$status" -eq 0 ]
  [[ "$output" == *"approve this .agent-sandbox for $PROJ? [y/N] agent-sandbox: approved."* ]]
  [[ "$output" == *"approve this link for $PROJ? [y/N] agent-sandbox: the link's record could not be written to $REC.links.lock; the file's approval stands, and the link stays unapproved (asked again at the next review)."* ]]
  [[ "$output" != *"not approved"* ]]
  [ -e "$TM" ] # the panes opened
  cmp -s "$REC.approved" "$PROJ/.agent-sandbox"
}

@test "--roles: the file approved as it is, and a link's record cannot be written: said with its path, and the panes open (#487)" {
  mkdir -p "$H/ext"
  ln -s "$H/ext" "$PROJ/x"
  printf '%s\t%s\t%s\t%s\t%s\n' "$PROJ/x" "$PROJ/x -> $H/ext" "$H/ext" dir read-write >"$REC.links.pending.r"
  mkdir "$REC.links.lock" # the record's lock cannot be opened
  run_engine_tty 'y\n' TMUX_DUMP="$TM" -- asb --roles a b
  [ "$status" -eq 0 ]
  [[ "$output" == *"approve this link for $PROJ? [y/N] agent-sandbox: the link's record could not be written to $REC.links.lock; the file's approval stands, and the link stays unapproved (asked again at the next review)."* ]]
  [[ "$output" != *"approve this .agent-sandbox"* ]]
  [ -e "$TM" ] # the panes opened
}

# The host's side (tests/python/test_watcher.py), as asb leaves it: beside a session that this stub never has, so it ends at its first look.
@test "--roles leaves the host's side of the session behind it, where the project has the markers' directory: what it takes and its log are said, by the name of the project's stores, and it holds no stream of asb's (#329, #416, T106)" {
  local log="$H/home/.local/state/agent-sandbox/.roles-resets/${PROJ//[^A-Za-z0-9-]/-}.log"
  run_engine TMUX_DUMP="$TM" -- asb --roles a
  [ "$status" -eq 0 ]
  [[ "$output" != *"the host takes"* ]]
  [ ! -e "$log" ]
  mkdir -p "$PROJ/.asb/coord/to"
  run_engine TMUX_DUMP="$TM" -- asb --roles a # and the run ends, with no process that has its output open
  [ "$status" -eq 0 ]
  [[ "$output" == *"the host takes resets: an empty .asb/coord/to/ROLE.reset types the role's fresh start (/clear) in that role's pane, then goes (log: $log)"* ]]
  [[ "$output" == *"the host takes restarts: "*"(log: $log)"*"To attach to it: tmux attach -t proj"* ]]
  wait_until -m "the host's side ended with the session" grep -q "tmux session 'proj' is gone; no more resets taken" "$log"
  # the log's directory is no profile's
  run_engine -- asb --list-all
  [[ "$output" != *"roles-resets"* ]]
}

@test "--roles without a terminal: a pending link already approved needs no review, the panes open (#401)" {
  mkdir -p "$H/ext"
  ln -s "$H/ext" "$PROJ/x"
  local l="$PROJ/x"$'\t'"$PROJ/x -> $H/ext"$'\t'"$H/ext"$'\t'dir$'\t'read-write
  mkdir -p "${REC%/*}"
  printf '%s\n' "$l" >"$REC.links.pending.r"
  printf '%s\n' "$l" >"$REC.links"
  run_engine TMUX_DUMP="$TM" -- asb --roles a b
  [ "$status" -eq 0 ] || {
    echo "$output" >&2
    return 1
  }
  [[ "$output" != *"needs your review"* ]]
  [ -e "$TM" ]
}
