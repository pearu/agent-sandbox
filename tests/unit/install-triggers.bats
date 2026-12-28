#!/usr/bin/env bats
# What installs an agent asb installs, besides `asb --install` (#6, D9, D10), and what a
# launch says of the version it runs (D8):
#   - `--agent AGENT --account NAME --login` installs the pin first, before the account's directory
#     is made, so a failed download leaves nothing; installed, it downloads nothing
#   - a launch at a terminal with nothing installed asks once, y/N, naming the size and
#     host the resolver gives; y installs and launches, anything else refuses with the
#     line that installs it; with no terminal it refuses at once, never asking
#   - the version on the launch line, `running V, pinned W` when it is older than the pin; in
#     the role's store (--status, --list) and the keeper's policy (a join, the busy
#     refusal after a switch)
# The claude profile is a copy whose resolver is the fake one of tests/unit/install.bats,
# reading a fake release source, $SRC/VERSION/{asset,sum,size}, from file://; nothing
# here reaches the network.

setup() {
  load "$BATS_TEST_DIRNAME/../helpers/common"
  make_harness
  PROJ="$(cd "$H/proj" && pwd -P)"
  ST="$H/home/.local/state/agent-sandbox"
  I="$ST/claude/install"
  ACC="$ST/claude/accounts"
  P="$H/profiles"
  SRC="$H/src"
  mkdir -p "$P" "$SRC"
  cp -a "$REPO_ROOT/profiles/claude" "$P/claude"
  printf '2.1.300\n2.1.321 pinned\n2.1.358\n' >"$P/claude/versions"
  cat >"$P/claude/resolve.sh" <<'EOF'
#!/usr/bin/env bash
v="$1" base="${3:?no BASE}"
d="${base#file://}/$v"
[[ -f "$d/sum" ]] || { echo "fake resolve.sh: no release $v" >&2; exit 1; }
command -v gpg >"$d/resolved" || :
printf 'file://%s/asset\t%s\t%s\n' "$d" "$(cat "$d/sum")" "$(cat "$d/size" 2>/dev/null)"
EOF
  chmod +x "$P/claude/resolve.sh"
  # the harness's installed stub, as the release's asset; then nothing installed
  cp "$STUB_AGENT_DIR/claude" "$H/stub-agent"
  rm -rf "$I"
  release 2.1.321
  release 2.1.300
  release 2.1.358
  release 9.9.9
  KNOBS=(AGENT_SANDBOX_PROFILE_DIR="$P" AGENT_SANDBOX_INSTALL_BASE="$SRC")
  REFUSAL="agent-sandbox: claude is not installed for agent-sandbox: install it, asb --install claude"
}

teardown() {
  rm -f "$H/hold" 2>/dev/null
  [[ -n "${BG_PID:-}" ]] && wait "$BG_PID" 2>/dev/null
  return 0
}

# release VERSION -- the source's VERSION: the stub agent as its asset, its SHA-256, size.
release() {
  mkdir -p "$SRC/$1"
  cp "$H/stub-agent" "$SRC/$1/asset"
  sha256sum "$SRC/$1/asset" | cut -d' ' -f1 >"$SRC/$1/sum"
  stat -c %s "$SRC/$1/asset" >"$SRC/$1/size"
}

# asb_install WORDS... -- asb --install WORDS, from the fake source. Inside a sandbox (a
# role running this suite) --install is the host's, refused there; so there the version
# is put where --install puts it -- install/VERSION/claude, current naming VERSION --
# for the tests that need it installed and are about the launch. --install itself is
# tested on the host (tests/unit/install.bats).
asb_install() {
  if inside_sandbox; then
    local v="${1#claude}"
    v="${v#@}"
    v="${v:-2.1.321}"
    mkdir -p "$I/$v"
    cp "$SRC/$v/asset" "$I/$v/claude"
    chmod +x "$I/$v/claude"
    ln -sfn "$v" "$I/current"
    return 0
  fi
  run_engine "${KNOBS[@]}" -- asb --install "$@"
  [ "$status" -eq 0 ]
}

# ---- --login installs first ----

@test "--login on an agent not installed: its pin installed first, saying size and host, then the account made and logged in" {
  require_host "asb --login is the host's; the engine refuses it inside a sandbox"
  # the tools env, whose gpg the resolver is to find before the host's; and a name of asb's own
  local tools="$H/home/.local/share/agent-sandbox/tools"
  mkdir -p "$tools/a/bin" "$tools/a/engine-bin"
  ln -s a "$tools/current"
  printf '#!/bin/sh\n' >"$tools/a/engine-bin/gpg"
  chmod +x "$tools/a/engine-bin/gpg"
  ln -s asb "$H/bin/box"
  run_engine "${KNOBS[@]}" -- box --agent claude --login
  [ "$status" -eq 2 ]
  [[ "$output" == *"box --agent claude --account NAME --login"* ]]
  run_engine "${KNOBS[@]}" -- asb --agent claude --account work --login
  # 1: the stub join logs nothing in, so the account has no login file afterwards
  [ "$status" -eq 1 ]
  [[ "$output" == *"--login: the account 'work' of claude has no login: there is no ~/.local/state/agent-sandbox/claude/accounts/work/.credentials.json" ]]
  [ "$(readlink "$I/current")" = 2.1.321 ]
  [ -x "$I/2.1.321/claude" ]
  [ "$(cat "$SRC/2.1.321/resolved")" = "$tools/a/engine-bin/gpg" ]
  [ -d "$ACC/work" ]
  [[ "$output" == *"agent-sandbox: --login: claude is not installed for agent-sandbox; installing its pinned version first
agent-sandbox: --install: downloading claude 2.1.321 for $(uname -m)-gnu, 0 MB, from file://$SRC/2.1.321/asset
agent-sandbox: --install: claude 2.1.321 is installed at ~/.local/state/agent-sandbox/claude/install/2.1.321/claude, and is now claude's current version
agent-sandbox: --login: made ~/.local/state/agent-sandbox/claude/accounts/work, the account 'work' of claude"* ]]
  # the login ran the installed agent
  [ "${JOINV[0]}" = "$I/2.1.321/claude" ]
}

# ---- a launch with the agent not installed ----

@test "a launch at a terminal, not installed: asked once with size and host; y installs the pin and launches it" {
  require_host "a launch asks to install a missing agent only on the host; inside a sandbox it refuses"
  # the tools env, whose gpg the resolver is to find before the host's
  local tools="$H/home/.local/share/agent-sandbox/tools"
  mkdir -p "$tools/a/bin" "$tools/a/engine-bin"
  ln -s a "$tools/current"
  printf '#!/bin/sh\n' >"$tools/a/engine-bin/gpg"
  chmod +x "$tools/a/engine-bin/gpg"
  run_engine_tty 'y\n' "${KNOBS[@]}" -- asb claude --version
  [ "$status" -eq 0 ]
  [ "$(cat "$SRC/2.1.321/resolved")" = "$tools/a/engine-bin/gpg" ]
  [[ "$output" == *"agent-sandbox: claude is not installed for agent-sandbox; looking up claude 2.1.321, its pinned version..."* ]]
  [[ "$output" == *"agent-sandbox: install claude 2.1.321 (0 MB from file://$SRC/2.1.321/asset)? [y/N] "* ]]
  [ "$(grep -c 'install claude 2.1.321 (' <<<"$output")" -eq 1 ]
  # the launch's own messages, not --install's
  [[ "$output" == *"agent-sandbox: claude 2.1.321 is installed at ~/.local/state/agent-sandbox/claude/install/2.1.321/claude, and is now claude's current version"* ]]
  [[ "$output" != *"--install:"* ]]
  [ "$(readlink "$I/current")" = 2.1.321 ]
  argv_has --ro-bind "$I/2.1.321" "$I/2.1.321"
}

@test "a bubblewrap below 0.12.0: a launch at a terminal is refused before it is asked to install; --login before it installs or makes the account" {
  require_host "a launch asks to install a missing agent only on the host; inside a sandbox it refuses"
  local before
  before="$(cd "$H/home" && find . | sort)"
  run_engine_tty 'y\n' "${KNOBS[@]}" AGENT_SANDBOX_TEST_BWRAP_VERSION=0.11.1 -- asb claude --version
  [ "$status" -eq 1 ]
  [[ "$output" == *"bubblewrap 0.11.1 ($H/bin/bwrap) is below 0.12.0"* ]]
  [[ "$output" != *"[y/N]"* ]]
  [[ "$output" != *"looking up claude"* ]]
  [ ! -e "$I" ]
  [ ! -e "$SRC/2.1.321/resolved" ]
  [ "$(cd "$H/home" && find . | sort)" = "$before" ]
  run_engine "${KNOBS[@]}" AGENT_SANDBOX_TEST_BWRAP_VERSION=0.11.1 -- asb --account other --login
  [ "$status" -eq 1 ]
  [[ "$output" == *"bubblewrap 0.11.1 ($H/bin/bwrap) is below 0.12.0"* ]]
  [[ "$output" != *"--login: made"* ]]
  [[ "$output" != *"installing its pinned version"* ]]
  [ ! -e "$ACC/other" ]
  [ ! -e "$I" ]
  [ "$(cd "$H/home" && find . | sort)" = "$before" ]
}

@test "a launch at a terminal inside a sandbox (AGENT_SANDBOX=1): never asked, the plain refusal" {
  run_engine_tty 'y
' AGENT_SANDBOX=1 "${KNOBS[@]}" -- asb claude --version
  [ "$status" -eq 1 ]
  [[ "$output" != *"[y/N]"* ]]
  [[ "$output" == *"$REFUSAL"* ]]
  [ ! -e "$SRC/2.1.321/resolved" ]
  [ ! -e "$I" ]
}

@test "the question comes after the launch's own checks: a dot-file review answered no asks nothing more and installs nothing" {
  require_host "the dot-file review is the host's; inside a sandbox there is no gate"
  printf '[allow]\nexample.org\n' >"$PROJ/.agent-sandbox"
  run_engine_tty 'n\ny\n' "${KNOBS[@]}" -- asb claude --version
  [ "$status" -ne 0 ]
  [[ "$output" == *"approve this .agent-sandbox"* ]]
  [[ "$output" != *"install claude"* ]]
  [ ! -e "$SRC/2.1.321/resolved" ]
  [ ! -e "$I" ]
  [ ! -s "$H/argv" ]
}

@test "at a terminal, --summarize and --serve never ask: the plain refusal, not a download before their own refusal" {
  local w
  for w in "--summarize claude" "--role r --serve claude"; do
    # shellcheck disable=SC2086 # the words, split
    run_engine_tty 'y\n' "${KNOBS[@]}" -- asb $w
    [ "$status" -eq 1 ]
    [[ "$output" != *"[y/N]"* ]]
    [[ "$output" == *"$REFUSAL"* ]]
    [ ! -e "$SRC/2.1.321/resolved" ]
    [ ! -e "$I" ]
  done
}

@test "at a terminal, --roles with an agent not installed refuses up front, never asking; nothing opens" {
  # a tmux that must never be reached (and never the default socket)
  printf '#!/bin/sh\necho "tmux called: $*" >>"%s/tmux.log"\nexit 1\n' "$H" >"$H/bin/tmux"
  chmod +x "$H/bin/tmux"
  run_engine_tty 'y\n' "${KNOBS[@]}" -- asb --roles a b --agent claude
  [ "$status" -eq 1 ]
  [[ "$output" != *"[y/N]"* ]]
  [[ "$output" == *"$REFUSAL"* ]]
  [[ "$output" == *"--roles: role 'a' cannot start; nothing was opened"* ]]
  [ ! -e "$H/tmux.log" ]
  [ ! -e "$I" ]
}

@test "a launch at a terminal, not installed: n (or nothing) refuses with the line that installs it; nothing is made" {
  require_host "a launch asks to install a missing agent only on the host; inside a sandbox it refuses"
  local a
  for a in 'n\n' '\n' ''; do
    run_engine_tty "$a" "${KNOBS[@]}" -- asb claude --version
    [ "$status" -eq 1 ]
    [[ "$output" == *"install claude 2.1.321 (0 MB from file://$SRC/2.1.321/asset)? [y/N] "* ]]
    [[ "$output" == *"$REFUSAL"* ]]
    [ ! -e "$I/current" ]
    [ ! -e "$I/2.1.321" ]
    [ ! -s "$H/argv" ]
  done
  # with the name that asb was called by
  ln -s asb "$H/bin/box"
  run_engine_tty 'n\n' "${KNOBS[@]}" -- box claude --version
  [ "$status" -eq 1 ]
  [[ "$output" == *"${REFUSAL/asb --install/box --install}"* ]]
}

@test "a launch at a terminal, not installed: Ctrl-C at the question ends asb, with nothing made and nothing more said" {
  require_host "a launch asks to install a missing agent only on the host; inside a sandbox it refuses"
  # typed when it is asked, at a terminal of asb's own, whose SIGINT is at its default: bats --jobs
  # may hand the test an ignored one (#424)
  cat >"$H/type.py" <<'PY'
import os, pty, signal, sys
pid, fd = pty.fork()
if pid == 0:
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    os.execvp(sys.argv[1], sys.argv[1:])
out = b""
while True:
    try:
        got = os.read(fd, 4096)
    except OSError:  # the terminal's end
        got = b""
    if not got:
        break
    out += got
    if got.rstrip().endswith(b"[y/N]"):
        os.write(fd, b"\3")
print(out.decode(), "ended by signal", os.WTERMSIG(os.waitpid(pid, 0)[1]))
PY
  run_engine "${KNOBS[@]}" -- /usr/bin/env python3 "$H/type.py" "$H/bin/asb" claude --version
  [ "$status" -eq 0 ]
  [[ "$output" == *"ended by signal 2" ]]
  [[ "$output" == *"install claude 2.1.321 (0 MB from file://$SRC/2.1.321/asset)? [y/N] "* ]]
  [[ "$output" != *"$REFUSAL"* ]]
  [ ! -e "$I" ]
  [ ! -s "$H/argv" ]
}

@test "a launch with no terminal, not installed: refused at once, never asked, nothing resolved or made" {
  run_engine "${KNOBS[@]}" -- asb claude -p hi </dev/null
  [ "$status" -eq 1 ]
  [ "$output" = "$REFUSAL" ]
  [ ! -e "$SRC/2.1.321/resolved" ]
  [ ! -e "$I" ]
  [ ! -s "$H/argv" ]
}

@test "at a terminal, --exec, a verb of the agent's, --serve and --summarize never ask: they refuse" {
  local w
  for w in "--profile claude --exec true" "claude agents" "--role r --serve claude" "--summarize claude"; do
    # shellcheck disable=SC2086 # the words, split
    run_engine_tty 'y\n' "${KNOBS[@]}" -- asb $w
    [ "$status" -eq 1 ]
    [[ "$output" != *"[y/N]"* ]]
    [[ "$output" != *"looking up"* ]]
    [[ "$output" == *"$REFUSAL"* ]]
    [ ! -e "$I/current" ]
    [ ! -e "$SRC/2.1.321/resolved" ]
  done
}

@test "a line that runs nothing asks for no binary: with the agent's install gone a role is looked at, ended and deleted, at a terminal unasked too" {
  asb_install claude
  engine_bg "${KNOBS[@]}" -- asb --role r claude --version
  rm -rf "$I"
  run_engine_tty 'y\n' "${KNOBS[@]}" -- asb --role r --status claude
  [ "$status" -eq 0 ]
  [[ "$output" == *"role 'r' of $PROJ: running"* && "$output" != *"$REFUSAL"* && "$output" != *"[y/N]"* ]]
  run_engine "${KNOBS[@]}" -- asb --role r --shutdown claude
  [ "$status" -eq 0 ]
  release_bg
  [ -d "$ST/claude/${PROJ//[^A-Za-z0-9-]/-}/r" ]
  run_engine "${KNOBS[@]}" -- asb --role r --reset skills claude
  [ "$status" -eq 0 ]
  run_engine "${KNOBS[@]}" -- asb --role r --delete claude
  [ "$status" -eq 0 ]
  [ ! -e "$ST/claude/${PROJ//[^A-Za-z0-9-]/-}/r" ]
}

@test "an answer to the offer that is not whole is no binary: the launch is refused, and runs nothing" {
  require_host "an install is offered on the host alone"
  local how w v="$I/2.1.321" said=$'2.1.321\t\tclaude 2.1.321'
  mkdir -p "$v"
  cp "$H/stub-agent" "$v/claude"
  : >"$H/text"
  # a Python that answers `which` by $H/how, and is itself for all else
  # shellcheck disable=SC2016 # the stand-in's own expansions
  printf '#!/bin/bash\nif [[ "$2" == which ]]; then . "%s/how"; else exec "%s" -I -S "$@"; fi\n' "$H" "$H/home/.local/share/agent-sandbox/python-env/current/env/bin/python3" >"$H/py"
  chmod +x "$H/py"
  # shellcheck disable=SC2034 # read by engine_cmd (common.bash), which has coverage.sh's there else
  AGENT_SANDBOX_TEST_PYTHON="$H/py"
  for how in 'exit 1' 'exit 0' 'exit 139' "printf '%s\\0' '$v/claude'" "printf '%s\\0' '$v/claude' '$v'" "printf '%s\\0' '$v/claude' '$v' '$said'; exit 1" "printf '%s\\0' '$v/claude' '$v' '$said' x" \
    "printf '%s\\0' '$H/nowhere' '' ''" "printf '%s\\0' '$H/text' '' ''" "printf '%s\\0' '' '' ''"; do
    printf '%s\n' "$how" >"$H/how"
    for w in "" "--preset none"; do
      # shellcheck disable=SC2086 # the words, split
      run_engine_tty '' "${KNOBS[@]}" -- asb $w claude --version
      [[ "$status" -eq 1 && ! -s "$H/argv" && "$output" != *"stub-agent argv"* ]] || {
        echo "$how: $status: $output"
        false
      }
    done
  done
  printf '%s\n' "printf '%s\\0' '$v/claude' '$v' '$said'" >"$H/how" # and a whole one is
  run_engine_tty '' "${KNOBS[@]}" -- asb claude --version
  [ "$status" -eq 0 ]
  grep -qxF "$v/claude" "$H/join"
}

# ---- the version: launch line, record, --status, --list, join ----

@test "the launch line names the version: the pin and a newer one of the table with --verbose only; running V, pinned W for an older one, and one that is untested, always" {
  asb_install claude
  run_engine "${KNOBS[@]}" -- asb claude --version
  [ "$status" -eq 0 ]
  grep -qxF "agent-sandbox: agent: claude 2.1.321" <<<"$output"
  run_engine "${KNOBS[@]}" AGENT_SANDBOX_VERBOSE= -- asb claude --version
  [ "$status" -eq 0 ]
  [[ "$output" != *"agent: claude"* ]]
  asb_install claude@2.1.300
  run_engine "${KNOBS[@]}" AGENT_SANDBOX_VERBOSE= -- asb claude --version
  [ "$status" -eq 0 ]
  [[ "$output" == *"agent-sandbox: agent: claude, running 2.1.300, pinned 2.1.321 (asb --install claude moves to the pin)"* ]]
  asb_install claude@9.9.9
  run_engine "${KNOBS[@]}" AGENT_SANDBOX_VERBOSE= -- asb claude --version
  [ "$status" -eq 0 ]
  [[ "$output" == *"agent-sandbox: agent: claude 9.9.9 (untested with asb; the pin is 2.1.321)"$'\n'* ]]
  # newer than the pin, and in the table: nothing is wrong with it
  asb_install claude@2.1.358
  run_engine "${KNOBS[@]}" AGENT_SANDBOX_VERBOSE= -- asb claude --version
  [ "$status" -eq 0 ]
  [[ "$output" != *"agent: claude"* ]]
  run_engine "${KNOBS[@]}" -- asb claude --version
  [[ "$output" == *"agent-sandbox: agent: claude 2.1.358, tested with asb (the pin is 2.1.321)"$'\n'* ]]
  # an agent named by its path has no version said
  run_engine "${KNOBS[@]}" -- asb --profile claude "$H/stub-agent" --version
  [ "$status" -eq 0 ]
  [[ "$output" != *"agent: claude"* ]]
}

@test "the version is recorded in the role's store per launch: --status says it, stopped and running; --list shows it" {
  asb_install claude@2.1.300
  run_engine "${KNOBS[@]}" -- asb claude --version
  [ "$status" -eq 0 ]
  local sb="$ST/claude/${PROJ//[^A-Za-z0-9-]/-}/default"
  [ "$(cat "$sb/version")" = "claude"$'\t'"2.1.300" ]
  run_engine "${KNOBS[@]}" -- asb --status claude
  [ "$status" -eq 0 ]
  [[ "$output" == *"  version: claude, running 2.1.300, pinned 2.1.321"* ]]
  run_engine "${KNOBS[@]}" -- asb --list
  [ "$status" -eq 0 ]
  [[ "$output" == *"claude 2.1.300, base"* ]]
  asb_install claude
  engine_bg "${KNOBS[@]}" -- asb claude --version
  run_engine "${KNOBS[@]}" -- asb --status claude
  [ "$status" -eq 0 ]
  [[ "$output" == *"running since"*"  version: claude 2.1.321"* ]]
  release_bg
  [ "$(cat "$sb/version")" = "claude"$'\t'"2.1.321" ]
  # a launch by path records no version
  run_engine "${KNOBS[@]}" -- asb --profile claude "$H/stub-agent" --version
  [ "$(cat "$sb/version")" = "claude"$'\t' ]
  run_engine "${KNOBS[@]}" -- asb --status claude
  [[ "$output" != *"version:"* ]]
}

@test "a join says the running role's version; a busy role refuses a launch after --install moved current, naming both versions" {
  asb_install claude
  engine_bg "${KNOBS[@]}" -- asb claude --version
  run_engine "${KNOBS[@]}" -- asb claude -p again
  [ "$status" -eq 0 ]
  [[ "$output" == *"agent-sandbox: agent: claude 2.1.321, the running role's"* ]]
  asb_install claude@2.1.300
  run_engine "${KNOBS[@]}" -- asb claude --version
  [ "$status" -ne 0 ]
  [[ "$output" == *"role 'default' is running with agent = $I/2.1.321/claude (claude 2.1.321), and this launch's agent asks for '$I/2.1.300/claude' (claude 2.1.300). A running role's policy cannot change"* ]]
  [ ! -s "$H/join" ]
  release_bg
}

@test "a join whose keeper's version row is not a version says no version line, and joins" {
  asb_install claude
  engine_bg "${KNOBS[@]}" -- asb claude --version
  local pol="$ST/claude/${PROJ//[^A-Za-z0-9-]/-}/default/keeper/policy"
  # shellcheck disable=SC2016 # the row's text, literally
  sed -i 's|^version\t[^\t]*\t|version\t../evil $(x)\t|' "$pol"
  grep -q '^version	\.\./evil' "$pol"
  run_engine "${KNOBS[@]}" -- asb claude -p again
  [ "$status" -eq 0 ]
  [[ "$output" != *"agent: claude"* ]]
  [[ "$output" != *evil* ]]
  [ -s "$H/join" ]
  release_bg
}

@test "at a terminal, a launch whose account is refused is refused for that first: no question, no not-installed line" {
  require_host "a launch asks to install a missing agent only on the host; inside a sandbox it refuses"
  run_engine_tty 'y\n' "${KNOBS[@]}" -- asb --account nosuch claude --version
  [ "$status" -eq 2 ]
  [[ "$output" == *"the account 'nosuch' (--account): there is no "*"log it in with asb --agent claude --account nosuch --login"* ]]
  [[ "$output" != *"[y/N]"* ]]
  [[ "$output" != *"is not installed"* ]]
  [ ! -e "$SRC/2.1.321/resolved" ]
  [ ! -e "$I" ]
}

@test "at a terminal, a launch that would join a live keeper asks nothing: the plain refusal" {
  asb_install claude@2.1.300
  engine_bg "${KNOBS[@]}" -- asb claude --version
  rm "$I/current"
  run_engine_tty 'y\n' "${KNOBS[@]}" -- asb claude -p again
  [ "$status" -eq 1 ]
  [[ "$output" != *"[y/N]"* ]]
  [[ "$output" == *"$REFUSAL"* ]]
  [ ! -e "$SRC/2.1.321/resolved" ]
  [ ! -e "$I/current" ]
  release_bg
}

@test "--preset none at a terminal is asked even while the default role's keeper is live (none has no keeper)" {
  require_host "a launch asks to install a missing agent only on the host; inside a sandbox it refuses"
  asb_install claude@2.1.300
  engine_bg "${KNOBS[@]}" -- asb claude --version
  rm "$I/current"
  run_engine_tty 'y\n' "${KNOBS[@]}" -- asb --preset none claude --version
  [ "$status" -eq 0 ]
  [ "$(grep -c 'install claude 2.1.321 (' <<<"$output")" -eq 1 ]
  [ "$(readlink "$I/current")" = 2.1.321 ]
  release_bg
}

@test "--preset none at a terminal, not installed: asked once; y installs and runs it with no sandbox" {
  require_host "a launch asks to install a missing agent only on the host; inside a sandbox it refuses"
  run_engine_tty 'y\n' "${KNOBS[@]}" -- asb --preset none claude --version
  [ "$status" -eq 0 ]
  [ "$(grep -c 'install claude 2.1.321 (' <<<"$output")" -eq 1 ]
  [[ "$output" == *"stub-agent argv: --version"* ]]
  [ "$(readlink "$I/current")" = 2.1.321 ]
}
