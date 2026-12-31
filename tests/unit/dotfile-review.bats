#!/usr/bin/env bats
# The dot-file review is part of the launch (#143): with someone at a terminal a new,
# changed or missing .agent-sandbox is shown -- the difference, against the approved
# content the store keeps -- and asked about; without one the launch refuses. Inside
# the sandbox the file is read-only unless a declaration says otherwise. Stub bwrap;
# run_engine_tty gives the engine a pty and types the answers.

setup() {
  load "$BATS_TEST_DIRNAME/../helpers/common"
  make_harness
  PROJ="$(cd "$H/proj" && pwd -P)"
  CFG="$H/home/.config/agent-sandbox"
  REC="$CFG/trust/$(printf '%s' "$PROJ" | sha256sum | cut -d' ' -f1)"
}

teardown() {
  rm -f "$H/hold" 2>/dev/null
  [[ -n "${BG_PID:-}" ]] && wait "$BG_PID" 2>/dev/null
  return 0
}

approve() { # approve the project's dot-file the way --trust does, content kept
  engine_cmd
  (cd "$PROJ" && printf 'y\nn\n' | env -i HOME="$H/home" PATH="$H/bin:/usr/bin:/bin" "${ENGINE_CMD[@]}" --trust >/dev/null 2>&1)
  [ -f "$REC" ] && [ -f "$REC.approved" ]
}

@test "a new dot-file at a terminal is shown whole and asked about; yes approves it, keeps its content, and launches" {
  printf '[allow]\npypi.org\n' >"$PROJ/.agent-sandbox"
  run_engine_tty 'y\n' -- asb claude --version
  [ "$status" -eq 0 ]
  [[ "$output" == *"[allow]"*"pypi.org"*"approve this .agent-sandbox"* ]]
  [[ "$output" == *"approved."* ]]
  [[ "$output" == *"session allowlist: pypi.org"* ]] # and the launch runs under it
  [ -s "$H/argv" ]
  cmp -s "$REC.approved" "$PROJ/.agent-sandbox" # the content is kept, for the next diff
}

@test "no at the terminal records nothing and launches nothing" {
  printf '[allow]\npypi.org\n' >"$PROJ/.agent-sandbox"
  run_engine_tty 'n\n' -- asb claude --version
  [ "$status" -eq 1 ]
  [[ "$output" == *"not approved."* ]]
  [ ! -e "$REC" ] && [ ! -e "$REC.approved" ]
  [ ! -s "$H/argv" ]
}

@test "a changed dot-file shows the difference against what was approved" {
  printf '[allow]\npypi.org\n' >"$PROJ/.agent-sandbox"
  approve
  printf '[allow]\npypi.org\nevil.example\n' >"$PROJ/.agent-sandbox"
  run_engine_tty 'n\n' -- asb claude --version
  [ "$status" -eq 1 ]
  [[ "$output" == *"has changed since you approved it"* ]]
  [[ "$output" == *"+evil.example"* ]] # the added line, as a diff shows it
  [[ "$output" != *"+pypi.org"* ]]     # and not the line that was already approved
  run_engine_tty 'y\n' -- asb claude --version
  [ "$status" -eq 0 ]
  [[ "$output" == *"session allowlist: pypi.org evil.example "* ]] # approved: now it applies
}

@test "without a terminal a changed file refuses, and --trust (answers on stdin) approves it" {
  printf '[allow]\npypi.org\n' >"$PROJ/.agent-sandbox"
  approve
  printf '[allow]\nfiles.example\n' >"$PROJ/.agent-sandbox"
  run_engine -- asb claude --version
  [ "$status" -eq 1 ]
  [[ "$output" == *"has changed since you approved it"*"launch from a terminal to be asked"*"--trust"* ]]
  [ ! -s "$H/argv" ]
  approve
  run_engine -- asb claude --version
  [ "$status" -eq 0 ]
  [[ "$output" == *"session allowlist: files.example"* ]]
}

@test "a missing approved dot-file at a terminal offers to forget the approval; no refuses, yes launches with the defaults" {
  printf '[allow]\npypi.org\n' >"$PROJ/.agent-sandbox"
  approve
  rm "$PROJ/.agent-sandbox"
  run_engine_tty 'n\n' -- asb claude --version
  [ "$status" -eq 1 ]
  [[ "$output" == *"has no .agent-sandbox, but one was approved earlier"*"pypi.org"* ]] # what was approved
  [ -f "$REC" ]
  [ ! -s "$H/argv" ]
  run_engine_tty 'y\n' -- asb claude --version
  [ "$status" -eq 0 ]
  [[ "$output" == *"approval forgotten"* ]]
  [ ! -e "$REC" ] && [ ! -e "$REC.approved" ]
  [[ "$output" != *"pypi.org"*"session allowlist"* ]]
}

@test "a join under a changed file is asked too, and joins under the keeper's policy either way" {
  printf '[allow]\npypi.org\n' >"$PROJ/.agent-sandbox"
  approve
  engine_bg -- asb claude --version
  printf '[allow]\nfiles.example\n' >"$PROJ/.agent-sandbox"
  run_engine_tty 'n\n' -- asb --role default claude --version
  [ "$status" -eq 0 ] # joined
  [[ "$output" == *"has changed since you approved it"* ]]
  [ ! -s "$H/argv" ] # no second launch
  [[ "$output" != *"agent-sandbox: approved."* ]]
  run_engine_tty 'y\n' -- asb --role default claude --version
  [ "$status" -eq 0 ]
  [[ "$output" == *"approved."* ]]
  [[ "$output" == *"the change applies at the next keeper"* ]] # the running role keeps its policy
  release_bg
  run_engine -- asb claude --version # the next keeper follows the answer
  [ "$status" -eq 0 ]
  [[ "$output" == *"session allowlist: files.example"* ]]
}

@test "AGENT_SANDBOX=1 on the host does not switch the gate off: only a real sandbox has no gate" {
  require_host "AGENT_SANDBOX=1 with pid 1 not bubblewrap is the host's case; inside a sandbox pid 1 is bwrap"
  # A project's own shell setup (a direnv .envrc) could set the marker; the file that
  # project ships must still be reviewed.
  printf '[allow]\nevil.example\n' >"$PROJ/.agent-sandbox"
  run_engine AGENT_SANDBOX=1 -- asb claude --version
  [ "$status" -eq 1 ]
  [[ "$output" == *"has never been approved"* ]]
  [ ! -s "$H/argv" ]
}

@test "a verb is not asked, and not refused, over a file never approved" {
  printf '[allow]\nevil.example\n' >"$PROJ/.agent-sandbox"
  run_engine_tty 'y\n' -- asb --status claude
  [ "$status" -eq 0 ]
  [[ "$output" != *"approve this"* ]]
  [[ "$output" == *"not running"* ]]
}

# ---- inside the sandbox the file is read-only (#143) ------------------------------

@test "inside the sandbox the dot-file is bound read-only by default" {
  printf '[allow]\npypi.org\n' >"$PROJ/.agent-sandbox"
  approve
  run_engine -- asb claude --version
  [ "$status" -eq 0 ]
  argv_has --ro-bind "$PROJ/.agent-sandbox" "$PROJ/.agent-sandbox"
  [[ "$output" != *"connect: ./.agent-sandbox"* ]]    # built in, so not reported at every launch
  [[ "$output" != *"'./.agent-sandbox' is a file"* ]] # nor its bind explained: nobody declared it
}

@test "not under --preset native, whose claim is that it differs from none in nothing" {
  printf '[allow]\npypi.org\n' >"$PROJ/.agent-sandbox"
  approve
  run_engine -- asb --preset native claude --version
  [ "$status" -eq 0 ]
  run ! argv_has --ro-bind "$PROJ/.agent-sandbox" "$PROJ/.agent-sandbox"
}

@test "a declaration may give the sandbox a copy of its own; read-write is refused" {
  printf '[allow]\npypi.org\n' >"$PROJ/.agent-sandbox"
  approve
  run_engine -- asb --connect './.agent-sandbox = copy' claude --version
  [ "$status" -eq 0 ]
  run ! argv_has --ro-bind "$PROJ/.agent-sandbox" "$PROJ/.agent-sandbox"
  local i found=0
  for ((i = 0; i + 1 < ${#ARGV[@]}; i++)); do
    [[ "${ARGV[i]}" == --bind && "${ARGV[i + 2]:-}" == "$PROJ/.agent-sandbox" && "${ARGV[i + 1]}" != "$PROJ/.agent-sandbox" ]] && found=1
  done
  ((found)) # the role's copy, not the project's file
  run_engine -- asb --connect './.agent-sandbox = read-write' claude --version
  [ "$status" -ne 0 ]
  [[ "$output" == *"read-write' is refused"*"#143"* ]]
  [ ! -s "$H/argv" ]
}

@test "with no dot-file nothing is bound for it: no mount point is left in the project" {
  run_engine -- asb claude --version
  [ "$status" -eq 0 ]
  run ! argv_has --ro-bind "$PROJ/.agent-sandbox" "$PROJ/.agent-sandbox"
  [ ! -e "$PROJ/.agent-sandbox" ]
}

# --check: the same review, asking nothing and recording nothing; for an author, CI or a
# pre-commit hook. Stdin is closed in every one: a question would find no answer.
check() {
  engine_cmd
  run bash -c 'cd "$1" && env -i HOME="$2" PATH="$3" "${@:4}" --check 2>&1 </dev/null' _ "$PROJ" "$H/home" "$H/bin:/usr/bin:/bin" "${ENGINE_CMD[@]}"
}

@test "--check on a new file shows it and its review notes, asks nothing, records nothing" {
  printf '[net]\nmode = open\n[bogus]\nx\n' >"$PROJ/.agent-sandbox"
  check
  [ "$status" -eq 0 ] # the text is one a launch accepts once approved
  [[ "$output" == *"mode = open"* ]]
  [[ "$output" == *"[net] mode = open: the egress allowlist is off, for every role"* ]]
  [[ "$output" == *"unknown section [bogus]"* ]]
  [[ "$output" == *"not approved yet; a launch asks first"*"--trust"* ]]
  [[ "$output" != *"approve this"* ]] # no question
  [ ! -e "$REC" ]                     # and no record
}

@test "--check exits non-zero when a launch would refuse: a control character, or a missing approved file" {
  printf '[allow]\npypi.org\033[2K\n' >"$PROJ/.agent-sandbox"
  check
  [ "$status" -eq 1 ]
  [[ "$output" == *"a launch refuses this file"* ]]
  printf '[allow]\npypi.org\n' >"$PROJ/.agent-sandbox"
  approve
  rm "$PROJ/.agent-sandbox"
  check
  [ "$status" -eq 1 ]
  [[ "$output" == *"one was approved earlier: a launch refuses"* ]]
  [ -f "$REC" ] # nothing forgotten either
}

# --check with a profile (named, or the only one): what the file means for a role, from
# the launch path itself, which stops before anything is started.
@test "--check shows the policy for the role the file names, and the mount plan, creating nothing" {
  printf '[sandbox]\nrole = impl\n[connect]\nartefacts = read-write native\n~/notes/ = read-only\n[connect:reviewer]\nmemory = read-only sandbox:@impl\n[connect:impl]\n' >"$PROJ/.agent-sandbox"
  check
  [ "$status" -eq 0 ]
  [[ "$output" == *"Policy: profile claude, role impl ([sandbox] role), preset inherit"* ]]
  [[ "$output" == *"roles in this file: impl, reviewer"* ]]
  [[ "$output" =~ artefacts\ +read-write\ +native\ +\.agent-sandbox\ \[connect\] ]]
  [[ "$output" =~ instructions\ +copy-on-write\ +native\ +preset\ inherit ]]
  [[ "$output" == *"Binds, outer first:"* ]]
  [[ "$output" =~ \~/notes\ +read-only\ +declared\;\ does\ not\ exist ]]
  [[ "$output" =~ \~/.claude/projects/\{slug\}/memory ]]
  [[ "$output" =~ \~/.claude/sessions\ +tmpfs\ +blanked\ every\ launch ]]
  [ ! -e "$REC" ] # nothing approved
  # no role, no record, no keeper: only the agent the harness installed (#6)
  [ "$(ls "$H/home/.local/state/agent-sandbox/claude")" = install ]
  [ ! -s "$H/argv" ] # bwrap never ran
}

@test "--check --role shows another role's policy, a sandbox: source resolved as a launch would" {
  printf '[connect:reviewer]\nmemory = read-only sandbox:@impl\n./.git/ = own\n[connect:impl]\n' >"$PROJ/.agent-sandbox"
  engine_cmd
  run bash -c 'cd "$1" && env -i HOME="$2" PATH="$3" AGENT_SANDBOX_PRESET=inherit "${@:4}" --check --role reviewer 2>&1 </dev/null' _ "$PROJ" "$H/home" "$H/bin:/usr/bin:/bin" "${ENGINE_CMD[@]}"
  [ "$status" -eq 0 ]
  [[ "$output" == *"role reviewer (--role)"* ]]
  [[ "$output" =~ memory\ +read-only\ +sandbox:@impl\ +\.agent-sandbox\ \[connect:reviewer\] ]]
  [[ "$output" == *"memory: sandbox:@impl: nothing there; skipped"* ]] # impl never ran, nothing native
  [[ "$output" =~ \./\.git\ +own\ +declared\;\ this\ role\'s\ own ]]
}

@test "--check shows the project's mode, in the policy and in the mount plan (#220)" {
  printf '[connect]\nproject = read-only\n./impl/ = read-write\n[connect:supervisor]\nproject = read-write\n[connect:*]\n' >"$PROJ/.agent-sandbox"
  check
  [ "$status" -eq 0 ]
  [[ "$output" =~ project\ +read-only\ +the\ working\ tree\ +\.agent-sandbox\ \[connect\] ]]
  [[ "$output" =~ read-only\ +the\ project ]]
  [ ! -e "$PROJ/impl" ] # nothing made
  engine_cmd
  run bash -c 'cd "$1" && env -i HOME="$2" PATH="$3" AGENT_SANDBOX_PRESET=inherit "${@:4}" --check --role supervisor 2>&1 </dev/null' _ "$PROJ" "$H/home" "$H/bin:/usr/bin:/bin" "${ENGINE_CMD[@]}"
  [ "$status" -eq 0 ]
  [[ "$output" =~ project\ +read-write\ +the\ working\ tree\ +\.agent-sandbox\ \[connect:supervisor\] ]]
  [[ "$output" =~ read-write\ +the\ project ]]
}

@test "--check says of a link that nobody approved what the launch says, at its place, and leaves nothing on record" {
  mkdir -p "$H/home/ext/d"
  ln -s "$H/home/ext" "$PROJ/l"
  printf '[connect]\n./l/d/ = read-only\n' >"$PROJ/.agent-sandbox"
  approve
  local before said
  before="$(find "$H/home" "$PROJ" | sort)"
  check
  [ "$status" -eq 0 ] # the file's: nothing in it is refused
  said="connect: $PROJ/l/d is reached through a symbolic link ($PROJ/l -> $H/home/ext) to ~/ext/d, which is outside the role's view: it stands for '$PROJ/l/d = read-only outside:~/ext/d', new or changed since you approved this project's links."
  [[ "$output" =~ \./l/d\ +read-only\ +"$said" ]]
  [[ "$output" == *"check: a launch would ask about what is said above first, and is refused where nobody can answer"* ]]
  [ "$(find "$H/home" "$PROJ" | sort)" = "$before" ]
  run_engine -- asb claude --version
  [ "$status" -eq 1 ]
  [[ "$output" == *"$said"* ]]
}

# check_role ROLE [VAR=value ...] -- `--check --role ROLE` from the project, in a clean environment.
check_role() {
  local role="$1"
  shift
  engine_cmd
  run bash -c 'r="$1" proj="$2" home="$3" path="$4" n="$5"; shift 5; eng=("${@:1:n}"); shift "$n"; cd "$proj" && env -i HOME="$home" PATH="$path" "$@" "${eng[@]}" --check --role "$r" 2>&1 </dev/null' \
    _ "$role" "$PROJ" "$H/home" "$H/bin:/usr/bin:/bin" "${#ENGINE_CMD[@]}" "${ENGINE_CMD[@]}" "$@"
}

@test "--check says where the role can act as you: none, a gh login, read only, git refused, ssh (#226)" {
  mkdir -p "$H/home/.config/gh" "$H/home/.config/agent-sandbox"
  : >"$H/home/.config/gh/hosts.yml"
  printf 'github.com\napi.github.com\n' >"$H/home/.config/agent-sandbox/allowlist.txt"
  printf '[env]\nMY_API_KEY\n[connect:writer]\ngh = read-only\n[connect:reader]\ngh = read-only\n[net:reader]\nretrieve-only = on\ngit = refuse\n[connect:plain]\n' >"$PROJ/.agent-sandbox"
  check_role plain
  [ "$status" -eq 0 ]
  [[ "$output" == *"Can act as you at"* ]]
  [[ "$output" =~ GitHub\ +no\ --\ no\ GitHub\ credential\ here ]]
  [[ "$output" =~ SSH\ +only\ the\ hosts\ a\ launch\ names\ with\ --ssh ]]
  [[ "$output" =~ MY_API_KEY\ +forwarded\ from\ your\ shell ]]
  check_role writer
  [[ "$output" =~ GitHub\ +YES\ --\ a\ gh\ login\ \(~/.config/gh,\ read-only\),\ writes\ included\;\ git\ transport\ allowed ]]
  check_role reader
  [[ "$output" =~ GitHub\ +read\ only\ --\ a\ gh\ login.*retrieve-only\ refuses\ every\ write.*git\ transport\ refused ]]
  [[ "$output" =~ SSH\ +only\ the\ hosts\ a\ launch\ names\ with\ --ssh,\ through\ the\ broker ]] # git = refuse does not close SSH (#293)
  # a forwarded GH_TOKEN is a credential when your shell has it, not when it does not
  check_role plain AGENT_SANDBOX_FORWARD=GH_TOKEN GH_TOKEN=x
  [[ "$output" =~ GitHub\ +YES\ --\ GH_TOKEN,\ forwarded ]]
  check_role plain AGENT_SANDBOX_FORWARD=GH_TOKEN
  [[ "$output" =~ GitHub\ +no\ -- ]]
  # a credential with no GitHub host reachable
  printf '[deny]\ngithub.com\napi.github.com\n' >>"$PROJ/.agent-sandbox"
  check_role writer
  [[ "$output" =~ GitHub\ +no\ --\ a\ credential.*but\ no\ GitHub\ host\ is\ reachable ]]
}

# github <<<OUTPUT -- what "Can act as you at" says of GitHub
github() { sed -n 's/^  GitHub  *//p'; }

@test "--check, where the role can act as you: whose credential it is, by the channel's source, under native, or by two at once" {
  mkdir -p "$H/home/.config/gh" "$H/home/.config/agent-sandbox" "$H/home/work"
  printf 'github.com\n' >"$H/home/.config/agent-sandbox/allowlist.txt"
  printf '[connect:r]\ngh = read-only\n[connect:w]\ngh = read-only outside:~/work\n' >"$PROJ/.agent-sandbox"
  check_role r
  # shellcheck disable=SC2016 # the sentence's own backquotes
  [ "$(github <<<"$output")" = 'no -- gh is connected but not logged in: run `gh auth login` on the host; a running role sees it at once' ]
  [[ "$output" =~ your\ agent\'s\ API\ +yes\ --\ your\ login,\ the\ identity\ every\ sandbox\ runs\ as ]]
  check_role r AGENT_SANDBOX_FORWARD='GH_TOKEN GITHUB_TOKEN MY_KEY MY_KEY' GH_TOKEN=x GITHUB_TOKEN=y
  [ "$(github <<<"$output")" = 'YES -- GH_TOKEN, forwarded; GITHUB_TOKEN, forwarded, writes included; git transport allowed' ]
  [ "$(grep -c '^  MY_KEY  *forwarded from your shell when set: acts wherever its service is reachable$' <<<"$output")" -eq 1 ]
  : >"$H/home/work/hosts.yml"
  check_role w
  [ "$(github <<<"$output")" = 'YES -- a gh login (~/work, read-only), writes included; git transport allowed' ]
  : >"$H/home/.config/gh/hosts.yml"
  rm "$PROJ/.agent-sandbox"
  engine_cmd
  run bash -c 'cd "$1" && env -i HOME="$2" PATH="$3" "${@:4}" --preset native --check claude 2>&1 </dev/null' _ "$PROJ" "$H/home" "$H/bin:/usr/bin:/bin" "${ENGINE_CMD[@]}"
  [ "$status" -eq 0 ]
  [ "$(github <<<"$output")" = 'YES -- your gh login (~/.config/gh), native, writes included; git transport allowed' ]
}

@test "--check, where the role can act as you: by what its network lets it do" {
  mkdir -p "$H/home/.config/gh" "$H/home/.config/agent-sandbox"
  : >"$H/home/.config/gh/hosts.yml"
  : >"$H/home/.config/agent-sandbox/allowlist.txt" # GitHub is on the project's list alone
  printf '%s\n' '[connect]' 'gh = read-only' '[connect:x]' '[allow:a]' 'github.com' '[allow:s]' '.github.com' '[allow:api]' 'api.github.com' '[net:none]' 'mode = none' '[net:open]' 'mode = open' \
    '[allow:f-*]' 'github.com' '[net:f-*]' 'git = fetch' '[net:f-strict]' 'mode = strict' >"$PROJ/.agent-sandbox"
  local login='a gh login (~/.config/gh, read-only)' role
  check_role x
  [ "$(github <<<"$output")" = "no -- a credential ($login), but no GitHub host is reachable" ]
  for role in a s api open; do
    check_role "$role"
    [ "$(github <<<"$output")" = "YES -- $login, writes included; git transport allowed" ]
  done
  check_role none
  [ "$(github <<<"$output")" = "no -- a credential ($login), but no GitHub host is reachable" ]
  [[ "$output" =~ SSH\ +no\ --\ no\ network ]]
  check_role f-proxy
  [ "$(github <<<"$output")" = "YES -- $login, writes included; git fetches but cannot push (proxy mode: binds the tools that use the proxy; strict binds every tool)" ]
  check_role f-strict
  [ "$(github <<<"$output")" = "YES -- $login, writes included; git fetches but cannot push" ]
  check_role x AGENT_SANDBOX_FORWARD=GH_TOKEN GH_TOKEN=x
  [ "$(github <<<"$output")" = "no -- a credential ($login; GH_TOKEN, forwarded), but no GitHub host is reachable" ]
}

@test "[ssh]: the review names the widening per section, and --check's SSH row the hosts with their source" {
  printf '[ssh:gh-fix-*]\ngithub.com\n[connect:gh-review-*]\n' >"$PROJ/.agent-sandbox"
  run_review
  [[ "$output" == *"[ssh:gh-fix-*] github.com: SSH to it as you, signed with your key through the broker, for the roles gh-fix-*; [net] git and retrieve-only do not reach into it: a push over SSH to a remote on it is possible where the account allows"*"approve this"* ]]
  check_role gh-fix-215
  [ "$status" -eq 0 ]
  [[ "$output" =~ SSH\ +github\.com\ \(\.agent-sandbox\ \[ssh:gh-fix-\*\]\)\ --\ through\ the\ broker\;\ plus\ any\ host\ a\ launch\ names\ with\ --ssh\;\ \[net\]\ git\ and\ retrieve-only\ do\ not\ reach\ into\ them:\ a\ push\ over\ SSH\ to\ a\ remote\ on\ them\ is\ possible\ where\ the\ account\ allows ]]
  [[ "$output" == *"roles in this file: "*"gh-fix-*"* ]]
  check_role gh-review-1
  [[ "$output" =~ SSH\ +only\ the\ hosts\ a\ launch\ names\ with\ --ssh ]]
  [[ "$output" != *"github.com (.agent-sandbox"* ]]
}

@test "[permissions]: the review names each rule as a widening, per section; --check lists the role's with their section" {
  printf '%s\n' '[permissions]' 'Bash(tail:*)' '[permissions:gate]' 'Bash(git push:*)' 'Bash(rm -rf' \
    '[connect:planner-*]' >"$PROJ/.agent-sandbox"
  run_review
  [[ "$output" == *"[permissions] Bash(tail:*): a permission rule the agent gets without asking you, for every role"*"approve this"* ]]
  [[ "$output" == *"[permissions:gate] Bash(git push:*): a permission rule the agent gets without asking you, for the roles gate"* ]]
  [[ "$output" == *"[permissions:gate] bad rule 'Bash(rm -rf' (a tool name, or Tool(specifier), as the agent's settings take it); ignoring"* ]]
  check_role gate
  [ "$status" -eq 0 ]
  [[ "$output" == *"permission rules the agent gets without asking: Bash(tail:*) ([permissions]), Bash(git push:*) ([permissions:gate])"* ]]
  [[ "$output" == *"roles in this file: "*"gate"* ]]
  check_role planner-1
  [[ "$output" == *"permission rules the agent gets without asking: Bash(tail:*) ([permissions])"$'\n'* ]]
  [[ "$output" != *"Bash(git push:*) ([permissions:gate])"* ]]
}

@test "--check exits non-zero when the policy is one a launch refuses" {
  printf '[connect]\ninstructions = readonly\n' >"$PROJ/.agent-sandbox"
  check
  [ "$status" -ne 0 ]
  [[ "$output" == *"unknown mode 'readonly'"* ]]
  [[ "$output" != *"Binds, outer first"* ]]
}

@test "--check orders what can reach a session by how it arrives, and says UNMEASURED where nothing is measured" {
  local other="$H/other"
  mkdir -p "$other"
  other="$(cd "$other" && pwd -P)"
  mkdir -p "$H/home/.claude/projects/$(printf '%s' "$other" | sed 's:[^A-Za-z0-9-]:-:g')/memory"
  printf '[connect]\nartefacts = read-write native\n[share-memory]\n%s\n' "$other" >"$PROJ/.agent-sandbox"
  check
  [ "$status" -eq 0 ]
  local reach
  reach="$(sed -n '/^Reaches this session/,/^Leaves this session/p' <<<"$output" | sed '1d')" # past the header
  [[ "$reach" =~ context\ +instructions ]]
  [[ "$reach" =~ context\ +skills\ +.*their\ descriptions\ are\ in\ every\ session ]]
  [[ "$reach" =~ searched\ +artefacts ]]
  [[ "$reach" =~ searched\ +memory\ of\ .*/other\ +read-only,\ from\ sandbox: ]]
  [[ "$reach" =~ --\ +workflows\ .*reach\ UNMEASURED ]]
  # context first, then searched, then the unmeasured
  [ "$(grep -n 'context ' <<<"$reach" | tail -1 | cut -d: -f1)" -lt "$(grep -n 'searched ' <<<"$reach" | head -1 | cut -d: -f1)" ]
  [ "$(grep -n 'searched ' <<<"$reach" | tail -1 | cut -d: -f1)" -lt "$(grep -n 'UNMEASURED' <<<"$reach" | head -1 | cut -d: -f1)" ]
  # what leaves: the read-write channel; the rest is this role's own, in one sentence
  [[ "$(sed -n '/^Leaves this session/,/^$/p' <<<"$output")" =~ searched\ +artefacts\ +read-write ]]
  [[ "$output" == *"This role's own, reaching no other session: "*"memory"* ]]
}

@test "every channel of the claude profile either has a measured reach or prints UNMEASURED" {
  local f="$REPO_ROOT/profiles/claude/agent-sandbox" ch
  # a reach value is one of the four words, with an optional note
  [ "$(grep -E '^reach' "$f" | grep -cvE '^reach *= *(context|searched|pointed|never)( -- .*)?$')" -eq 0 ]
  for ch in instructions settings skills agents memory artefacts projects; do
    sed -n "/^\[channel:$ch\]/,/^\[/p" "$f" | grep -qE '^reach *= *(context|searched|pointed|never)'
  done
}

@test "--check names the lines that change nothing for the role, and not an override that does" {
  local nomem="$H/nomem"
  mkdir -p "$nomem"
  printf '[sandbox]\npreset = inherit\n[connect]\ninstructions = copy-on-write\nartefacts = own\nartefacts = read-write native\nmemory = read-write\n[connect:reviewer]\nmemory = own\n[connect:*]\n[share-memory]\n%s\n' "$nomem" >"$PROJ/.agent-sandbox"
  engine_cmd
  run bash -c 'cd "$1" && env -i HOME="$2" PATH="$3" "${@:4}" --check --role reviewer 2>&1 </dev/null' _ "$PROJ" "$H/home" "$H/bin:/usr/bin:/bin" "${ENGINE_CMD[@]}"
  [ "$status" -eq 0 ] # advice, not a refusal
  local ne
  ne="$(sed -n '/^Lines with no effect/,/^$/p' <<<"$output")"
  [[ "$ne" == *"[connect] artefacts: set twice; the earlier 'artefacts = own' never applies"* ]]
  [[ "$ne" == *"[connect] instructions = copy-on-write: already preset inherit's rung"* ]]
  [[ "$ne" == *"[share-memory] "*"nomem: nothing to share yet"* ]]
  # reviewer's memory = own restates the rung but overrides [connect]'s read-write: it acts
  [[ "$ne" != *"memory = own"* ]]
}

@test "--check says nothing about no-effect lines when there are none" {
  printf '[connect]\nartefacts = read-write native\n' >"$PROJ/.agent-sandbox"
  check
  [ "$status" -eq 0 ]
  [[ "$output" != *"Lines with no effect"* ]]
}

@test "--check lists what in the agent's base no channel, hide or visible line covers (#82)" {
  local c="$H/home/.claude"
  mkdir -p "$c/gh" "$c/debug" "$c/cache" "$c/newdir" "$c/partdir/inner" "$c/telemetry"
  : >"$c/settings.json"
  : >"$c/unknown.json"
  : >"$c/cache/other"
  : >"$c/.hidden-state"
  local f
  for f in policy-limits.json.signature.json policy-limits.json.signature-iat.json \
    remote-settings.json.signature.json remote-settings.json.signature-iat.json \
    remote-settings.json.synced-at; do : >"$c/$f"; done
  : >"$c/stats-cache.json"
  printf '[claude]\nhide = newdir partdir/inner\n' >"$PROJ/.agent-sandbox"
  check
  [ "$status" -eq 0 ]
  local u
  u="$(sed -n '/^Unclassified in/,/^$/p' <<<"$output")"
  [[ "$u" == *"unknown.json"* ]]
  [[ "$u" == *".hidden-state"* ]]
  [[ "$u" == *"partdir/ -- only inner is classified"* ]]
  [[ "$u" != *"cache"* ]]         # visible: native on purpose, changelog.md its channel (#109)
  [[ "$u" != *"telemetry"* ]]     # visible
  [[ "$u" != *"gh/"* ]]           # hidden: a login left there by the first gh channel
  [[ "$u" != *"debug/"* ]]        # hidden by the profile
  [[ "$u" != *"settings.json"* ]] # a channel
  [[ "$u" != *"newdir"* ]]        # hidden by the project's [claude] hide
  [[ "$u" != *"signature"* ]]     # the policy channel's, with the bodies (#355)
  [[ "$u" != *"synced-at"* ]]
}

@test "a refusal that names where a link leads is one line, with what prints: --check, and a launch" {
  local to words
  to="$H/home/.ssh/$(printf 'k\033[2K\nagent-sandbox: approved')"
  mkdir -p "$H/home/.ssh"
  ln -s "$to" "$PROJ/sub"
  printf '[connect]\n./sub/ = read-only\n' >"$PROJ/.agent-sandbox"
  approve
  for words in "--profile claude --check" "claude"; do
    # shellcheck disable=SC2086 # the words of a line
    RUN_CWD="$PROJ" run_engine LC_ALL=C.UTF-8 -- asb $words </dev/null
    [ "$status" -eq 1 ]
    [[ "$output" != *$'\033'* && "$output" != *$'\n'"agent-sandbox: approved' "* ]]
    [[ "$output" == *"$H/home/.ssh/k^[[2K^Jagent-sandbox: approved"* ]]
  done
}

@test "--check shows the name of an entry of the agent's base with what prints, on a line of its own" {
  local c="$H/home/.claude" u
  mkdir -p "$c"
  : >"$c/$(printf 'zz\n\nPolicy: profile claude, preset x')"
  : >"$c/$(printf 'yy\033[1A\033[2Kend')"
  : >"$c/new.json"
  check
  [ "$status" -eq 0 ]
  [[ "$output" != *$'\033'* ]]
  u="$(sed -n '/^Unclassified in/,/^$/p' <<<"$output")"
  [ "$(tail -n +2 <<<"$u")" = "  new.json"$'\n''  yy^[[1A^[[2Kend'$'\n''  zz^J^JPolicy: profile claude, preset x' ]
}

@test "[ssh] under [net] git = refuse, fetch or retrieve-only: the review, --check's git line and SSH row say a push over SSH to the host is possible (#293)" {
  local g
  for g in refuse fetch allow; do
    printf '[ssh:impl-*]\nacct-hosta\n[net:impl-*]\ngit = %s\nretrieve-only = on\n[connect:supervisor]\n' "$g" >"$PROJ/.agent-sandbox"
    run_review
    [[ "$output" == *"[ssh:impl-*] acct-hosta: SSH to it as you, signed with your key through the broker, for the roles impl-*; [net] git and retrieve-only do not reach into it: a push over SSH to a remote on it is possible where the account allows"* ]]
    check_role impl-1
    [ "$status" -eq 0 ]
    [[ "$output" != *"and --ssh"* ]]
    [[ "$output" != *"--ssh is refused"* ]]
    case "$g" in
      refuse) [[ "$output" == *"  git transport: refused -- git over HTTPS to any host"$'\n'* ]] ;;
      fetch) [[ "$output" == *"  git transport: fetch only -- a push over HTTPS is refused"$'\n'* ]] ;;
      allow) [[ "$output" != *"git transport:"* ]] ;;
    esac
    [[ "$output" =~ SSH\ +acct-hosta\ \(\.agent-sandbox\ \[ssh:impl-\*\]\)\ --\ through\ the\ broker\;\ plus\ any\ host\ a\ launch\ names\ with\ --ssh\;\ \[net\]\ git\ and\ retrieve-only\ do\ not\ reach\ into\ them:\ a\ push\ over\ SSH\ to\ a\ remote\ on\ them\ is\ possible\ where\ the\ account\ allows ]]
  done
}

# ---- the review against the approval (#491): what is new to be trusted, the rest counted ----

# held OUTPUT -- the count OUTPUT's summary line gives, or nothing when there is none.
held() { sed -n 's/^agent-sandbox: \(\x1b\[2m\)\{0,1\}\([0-9][0-9]*\) notes\{0,1\} as in your approval, not shown; .*/\2/p' <<<"$1"; }

# approve_as TEXT -- TEXT recorded as approved, content kept, as --trust does; then the
# file is what it was.
approve_as() {
  local now
  now="$(cat "$PROJ/.agent-sandbox" 2>/dev/null || true)"
  printf '%s' "$1" >"$PROJ/.agent-sandbox"
  approve
  printf '%s\n' "$now" >"$PROJ/.agent-sandbox"
}

PERM_NOTE="a permission rule the agent gets without asking you, for every role"

@test "a one-line change to an approved roles-model file: the added line's note, not an untouched line's, and the rest counted exactly (#491)" {
  git -C "$PROJ" init -q
  git -C "$PROJ" -c user.name=t -c user.email=t@example.org commit -q --allow-empty -m init
  engine_cmd
  (cd "$PROJ" && env -i HOME="$H/home" PATH="$H/bin:/usr/bin:/bin" "${ENGINE_CMD[@]}" --init roles </dev/null >/dev/null 2>&1)
  approve
  printf '\n[ssh]\ngithub.com\n' >>"$PROJ/.agent-sandbox"
  # the whole review counts the notes the file now gives: every line it prints but the question
  run_review "$PROJ" --all
  [[ "$output" != *"warning — "* ]]
  [[ "$output" != *"refused — "* ]]
  local all
  all="$(grep -c '^agent-sandbox: ' <<<"$output")"
  run_review
  [[ "$output" == *$'\n'"agent-sandbox: new — .agent-sandbox: [ssh] github.com: SSH to it as you"* ]]
  [[ "$output" != *"[agent:gate] effort = low"* ]]
  [ "$(held "$output")" -eq "$((all - 2))" ] # all but the question and the new note
  [ "$(grep -c '^agent-sandbox: new — ' <<<"$output")" -eq 1 ]
}

@test "a change that alters another line's note shows that note, and what it said before as no longer in force (#491)" {
  approve_as $'[ssh]\nbox\n'
  printf '[ssh]\nbox\n[remote:box]\nhost = box.example\nport = 2222\n' >"$PROJ/.agent-sandbox"
  run_review
  [[ "$output" == *$'\n'"agent-sandbox: new — .agent-sandbox: [ssh] box: SSH to it as you"*"; box is the remote box of this file, [remote:box]"$'\n'* ]]
  [[ "$output" == *$'\n'"agent-sandbox: no longer in force (approved before, not in the file now):"$'\n'"agent-sandbox: no longer — .agent-sandbox: [ssh] box: SSH to it as you"*"where the account allows"$'\n'* ]]
}

@test "--apply's review is --trust's: whole with --all, and for the profile that the line chose (T104)" {
  mkdir -p "$H/home/.claude"
  printf '[permissions]\nRead\n' >"$PROJ/.agent-sandbox"
  approve
  printf '[permissions]\nRead\n[connect]\n~/.claude = read-only\n' >"$PROJ/.agent-sandbox"
  engine_cmd
  # shellcheck disable=SC2016 # expanded by the inner bash
  local asb='cd "$1" && printf "n\n" | env -i HOME="$2" PATH="$3" "${@:4}" --apply "[permissions]" Read 2>&1'
  local held="1 note as in your approval, not shown" claude="(profile claude); a launch refuses the line"
  run bash -c "$asb" _ "$PROJ" "$H/home" "$H/bin:/usr/bin:/bin" "${ENGINE_CMD[@]}"
  [[ "$output" == *"$claude"*"$held"* ]]
  run bash -c "$asb" _ "$PROJ" "$H/home" "$H/bin:/usr/bin:/bin" "${ENGINE_CMD[@]}" --all
  [[ "$output" == *"[permissions] Read: $PERM_NOTE"*"$claude"* && "$output" != *"$held"* ]]
  run bash -c "$asb" _ "$PROJ" "$H/home" "$H/bin:/usr/bin:/bin" "${ENGINE_CMD[@]}" --profile sshd
  [[ "$output" == *"$held"* && "$output" != *"$claude"* ]]
}

@test "a locale that the host has not, as an ssh login brings one: no verb warns of it, and what prints is shown as it is" {
  printf '[allow]\npypi.org # n\303\244ide\n' >"$PROJ/.agent-sandbox"
  local l w
  for l in LANG=xx_YY.UTF-8 LC_CTYPE=xx_YY.utf8; do
    for w in "--trust --yes" "--check --all" "--status" "claude --version" "--apply [allow] pypi.org"; do
      # shellcheck disable=SC2086 # a verb and its words
      run_engine "$l" -- asb $w </dev/null
      [[ "$output" != *setlocale* ]]
      [[ "$w" != --check* || "$output" == *$'n\303\244ide'* ]]
    done
    rm -rf "$H/home/.config/agent-sandbox/trust"
  done
}

@test "--check of a file that has no section for the role shows the file, and then says that a launch is refused" {
  local w
  local -a a
  printf '[connect:b]\nskills = own\n[deny]\nx.example\n' >"$H/proj/.agent-sandbox"
  for w in "--check" "--check claude" "--role a --check"; do
    read -r -a a <<<"$w"
    run_engine -- asb "${a[@]}"
    [ "$status" -eq 1 ]
    [[ "$output" == *"x.example"*"matches no role section of .agent-sandbox (it has: b)"* ]]
  done
}
