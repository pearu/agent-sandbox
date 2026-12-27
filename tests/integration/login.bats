#!/usr/bin/env bats
# An account's login, whole (#355): `asb --account NAME --login` by the real engine, in a real sandbox, at a
# real terminal. The agent is a stand-in, `acct`, whose login asks for a code that the terminal does not
# show, and writes it where its login is kept. No vendor is asked anything.

setup() {
  load "$BATS_TEST_DIRNAME/../helpers/common"
  load "$BATS_TEST_DIRNAME/../helpers/integration"
  require_bwrap
  require_host "asb --login is the host's; the engine refuses it inside a sandbox"
  make_integration <<<'#!/bin/sh'
  mkdir -p "$IPROFILES/acct" "$IHOME/.acct"
  printf ':\n' >"$IPROFILES/acct/profile.sh"
  printf '[agent]\nbase = ~/.acct\naccount-paths = .login\nlogin = auth login\n' >"$IPROFILES/acct/agent-sandbox"
  # the agent: says where it runs, and on what; asks as a vendor's does
  cat >"$I/bin/acct" <<'AGENT'
#!/bin/bash
[[ "$*" == "auth login" ]] || exit 9
[[ -e /proc/1/comm && "$(cat /proc/1/comm)" == bwrap ]] && echo "inside a sandbox, in $PWD"
echo "there before: $(ls -A ~/.acct | tr '\n' ' ')"
read -rsp "Paste the code: " code || exit 8
printf '%s' "$code" >~/.acct/.login
echo; echo "Logged in."
AGENT
  chmod +x "$I/bin/acct"
  ACCOUNT="$IHOME/.local/state/agent-sandbox/acct/accounts/work"
  SCRATCH="$IHOME/.cache/agent-sandbox/account-login"
  STORES="$IHOME/.local/state/agent-sandbox/acct/${SCRATCH//[^A-Za-z0-9-]/-}/account-login"
  # terminal.py WHEN KEYS WORDS... -- WORDS at a terminal of their own; KEYS typed once WHEN is seen, `-` for none, or `!FILE`, the
  # wait until FILE is there before them; what is shown, and the status, or minus the signal
  cat >"$I/terminal.py" <<'PY'
import os, pty, signal, sys, time
when, keys, words = sys.argv[1].encode(), sys.argv[2], sys.argv[3:]
pid, fd = pty.fork()
if pid == 0:
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    os.execvp(words[0], words)
with open(sys.argv[0] + ".pid", "w") as f:  # of a session of its own, which is all of --login but the keeper
    f.write(str(pid))
out = b""
while True:
    try:
        got = os.read(fd, 4096)
    except OSError:
        got = b""
    if not got:
        break
    out += got
    if when in out and keys != "-":
        if keys.startswith("!"):
            open(keys[1:] + ".up", "w").close()
            end = time.monotonic() + 60
            while not os.path.exists(keys[1:]) and time.monotonic() < end:
                time.sleep(0.05)  # wait-ok: an event wait on the test's file
            keys = "late-code\n"
        os.write(fd, keys.encode())
        keys = "-"
sys.stdout.write(out.decode("utf-8", "replace").replace("\r\n", "\n"))
print("status", os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1]))
PY
}

teardown() {
  : >"$I/go" 2>/dev/null
  [[ -z "${FIRST:-}" ]] || wait "$FIRST" 2>/dev/null
  return 0
}

# login KEYS -- the login of the account work, KEYS typed as it asks; $output, $status 0. The keeper goes at once, or after
# asb's own grace where DEFAULT_GRACE is set
login() {
  local -a grace=(AGENT_SANDBOX_KEEPER_GRACE=0)
  [[ -z "${DEFAULT_GRACE:-}" ]] || grace=()
  (cd "$IWORK" && timeout 90 env -i HOME="$IHOME" PATH="$I/bin:/usr/bin:/bin" USER="$(id -un)" TERM=xterm AGENT_SANDBOX_PROFILE_DIR="$IPROFILES" \
    AGENT_SANDBOX_SESSION_BASE="$I/base" ${grace[@]+"${grace[@]}"} AGENT_SANDBOX_NET=none AGENT_SANDBOX_CONNECT=nonsense \
    python3 "$I/terminal.py" "Paste the code: " "$1" "$ENGINE" --agent acct --account work --login)
}

@test "--login, whole: the agent's login in a sandbox at the terminal, what is typed not shown, the account logged in, nothing else left" {
  run login $'secret-code\n'
  echo "$output"
  [ "$status" -eq 0 ]
  [[ "$output" == *"--login: made ~/.local/state/agent-sandbox/acct/accounts/work, the account 'work' of acct"*"the code is not shown as you paste it."*"inside a sandbox, in $SCRATCH"*"Logged in."*"--login: the account 'work' of acct has its login: ~/.local/state/agent-sandbox/acct/accounts/work/.login
status 0" ]]
  [[ "$output" != *secret-code* ]]
  [ "$(cat "$ACCOUNT/.login")" = secret-code ]
  [ "$(stat -c %a "$ACCOUNT")" = 700 ]
  [ ! -e "${STORES%/*}" ]
  [ -z "$(ls -A "$SCRATCH")" ]
  [ ! -e "$IHOME/.acct/.login" ] # the base's is not touched
  # and again: a re-login finds the account as it is
  run login $'second-code\n'
  [[ "$output" == *"there before: "*".login"*"status 0" ]]
  [ "$(cat "$ACCOUNT/.login")" = second-code ]
}

@test "--login, with the keeper's own grace: the keeper that is idle after it is ended, and a second login at once goes on (T105)" {
  DEFAULT_GRACE=1
  run login $'secret-code\n'
  echo "$output"
  [[ "$output" == *"has its login"*"status 0" ]]
  [[ "$output" != *"unbound variable"* && "$output" != *"still at"* ]]
  [ ! -e "${STORES%/*}" ]
  run login $'second-code\n'
  echo "$output"
  [[ "$output" == *"has its login"*"status 0" ]]
  [ "$(cat "$ACCOUNT/.login")" = second-code ]
  [ ! -e "${STORES%/*}" ]
}

@test "--login whose agent leaves its daemon running: the stores stay with it, and go once it is ended (T105)" {
  DEFAULT_GRACE=1
  printf 'daemon = daemon run\n' >>"$IPROFILES/acct/agent-sandbox"
  cat >>"$I/bin/acct" <<'AGENT'
[[ "$code" != secret-code ]] || {
  setsid python3 -c 'import time; open(".up", "w").close(); time.sleep(300)' daemon run </dev/null >/dev/null 2>&1 & # wait-ok: a process that only has to live (the daemon)
  until [[ -e .up ]]; do sleep 0.05; done # wait-ok: a poll for the file that the daemon writes
}
AGENT
  run login $'secret-code\n'
  echo "$output"
  [[ "$output" == *"--login: the login role's stores are still at "*"once it has ended, the next login removes them"*"has its login"*"status 0" ]]
  [ -d "$STORES" ]
  run login $'second-code\n'
  [[ "$output" == *"--login: something still runs in the login's role "*"status 2" ]]
  [ ! -e "$STORES/keeper/stop" ] # nor was the keeper told to end: the profile's words for a daemon were given
  (cd "$SCRATCH" && env -i HOME="$IHOME" PATH="$I/bin:/usr/bin:/bin" USER="$(id -un)" AGENT_SANDBOX_PROFILE_DIR="$IPROFILES" \
    AGENT_SANDBOX_SESSION_BASE="$I/base" "$ENGINE" --role account-login --shutdown acct)
  run login $'second-code\n'
  echo "$output"
  [[ "$output" == *"has its login"*"status 0" ]]
  [ ! -e "${STORES%/*}" ]
}

@test "--login, Ctrl-C at the code: the login ends by it, asb goes on to remove its stores and says that there is no login" {
  run login $'\003'
  echo "$output"
  [[ "$output" == *"Paste the code: "*"--login: the login ended with status 130"*"--login: the account 'work' of acct has no login: there is no ~/.local/state/agent-sandbox/acct/accounts/work/.login
status 130" ]]
  [ ! -e "$ACCOUNT/.login" ]
  [ ! -e "${STORES%/*}" ]
}

@test "--login while a login runs: refused, and the one that runs is not ended" {
  login "!$I/go" >"$I/first" 2>&1 &
  FIRST=$!
  wait_until -m "the first login asks" test -e "$I/go.up"
  run login $'secret-code\n'
  echo "$output"
  [[ "$output" == *"--login: something still runs in the login's role (account-login of $SCRATCH); finish it, or end it with: cd $SCRATCH && agent-sandbox --role account-login --shutdown acct
status 2" ]]
  : >"$I/go"
  wait "$FIRST"
  FIRST=""
  cat "$I/first"
  [[ "$(cat "$I/first")" == *"has its login"*"status 0" ]]
  [ "$(cat "$ACCOUNT/.login")" = late-code ]
  [ ! -e "${STORES%/*}" ]
}

@test "--login killed outright: the next one removes the stores first, and logs in" {
  login "!$I/go" >"$I/first" 2>&1 &
  FIRST=$!
  wait_until -m "the first login asks" test -e "$I/go.up"
  : >"$STORES/left-by-the-first"
  pkill -KILL -s "$(cat "$I/terminal.py.pid")"
  wait "$FIRST"
  FIRST=""
  [[ "$(cat "$I/first")" == *"status -9" ]]
  [ -e "$STORES/left-by-the-first" ]
  run login $'secret-code\n'
  echo "$output"
  [[ "$output" == *"has its login"*"status 0" ]]
  [ "$(cat "$ACCOUNT/.login")" = secret-code ]
  [ ! -e "${STORES%/*}" ]
}
