#!/usr/bin/env bats
# What a launch gives at a path, the role cannot move (the pins), and the links on the way
# of a declared path, through the whole of asb: the launches of each kind, and the shipped
# models' roles. Which directory is pinned, where it stands among bwrap's words, and what a
# link makes of a mount, case by case: tests/python/test_pins.py and test_launch_links.py;
# the launch's one question: test_mounted.py. The real mounts are
# tests/integration/ro-pins.bats'.

setup() {
  load "$BATS_TEST_DIRNAME/../helpers/common"
}

# in_project -- a home and a project of its own: H, and PROJ, by its real path
in_project() {
  make_harness
  PROJ="$(cd "$H/proj" && pwd -P)"
}

# model NAME -- `asb --init NAME --no-env` in a fresh git project, approved as `--trust`
# records it: the model's pins, with no environment (T77's default is init-*.bats').
model() {
  in_project
  git -C "$PROJ" init -q
  git -C "$PROJ" -c user.name=t -c user.email=t@example.org commit -q --allow-empty -m init
  engine_cmd
  run bash -c 'cd "$1" && env -i HOME="$2" PATH="$3" "${@:5}" --init "$4" --no-env 2>&1 </dev/null' _ "$PROJ" "$H/home" "$H/bin:/usr/bin:/bin" "$1" "${ENGINE_CMD[@]}"
  [ "$status" -eq 0 ]
  engine_cmd
  run bash -c 'cd "$1" && printf "y\nn\n" | env -i HOME="$2" PATH="$3" "${@:4}" --trust 2>&1' _ "$PROJ" "$H/home" "$H/bin:/usr/bin:/bin" "${ENGINE_CMD[@]}"
  [ "$status" -eq 0 ]
}

# pinned ROLE [DIR...] -- ROLE's launch pins exactly DIRs (relative to the project).
pinned() {
  local role="$1" d want=""
  shift
  run_engine AGENT_SANDBOX_NET=none -- asb --role "$role" claude --version
  [ "$status" -eq 0 ]
  for d in "$@"; do
    argv_has --bind "$PROJ/$d" "$PROJ/$d"
    want+="${want:+, }./$d"
  done
  if (($#)); then
    printf '%s\n' "$output" | grep -qxF "agent-sandbox: pinned, on the way to a declared path or its source (the role cannot rename, remove or replace them): $want" \
      || {
        printf '%s\n' "$output" | grep -F 'pinned' >&2
        return 1
      }
  else
    [[ "$output" != *"pinned, on the way"* ]]
    run ! argv_has --bind "$PROJ/.asb" "$PROJ/.asb"
  fi
}

# cache_pins MODEL ROLE=PINS... -- with ~/.claude/cache/changelog.md in the home (the
# changelog channel's file), each ROLE's launch under the model's own preset pins exactly
# PINS (comma-separated, any order) and ~/.claude/cache. Without the file (NOCACHE=1) the
# same: the launch makes ~/.claude/cache where bwrap would make it for the channel's own
# store, and pins it at once; with HOME a symbolic link to the home (HLINK=1), the same.
cache_pins() {
  model "$1"
  shift
  local -a envs=(AGENT_SANDBOX_NET=none)
  if [[ "${HLINK:-0}" == 1 ]]; then
    ln -s home "$H/hlink"
    envs+=(HOME="$H/hlink")
  fi
  if [[ "${NOCACHE:-0}" != 1 ]]; then
    mkdir -p "$H/home/.claude/cache"
    printf 'log\n' >"$H/home/.claude/cache/changelog.md"
  fi
  local rp role want got
  for rp in "$@"; do
    role="${rp%%=*}" want="${rp#*=}"
    TEST_PRESET='' run_engine "${envs[@]}" -- asb --role "$role" claude --version
    [ "$status" -eq 0 ] || {
      echo "$role: refused: $output" >&2
      return 1
    }
    # shellcheck disable=SC2088 # the message's own ~
    want="$({
      tr ',' '\n' <<<"$want"
      echo '~/.claude/cache'
    } | grep . | sort | paste -sd' ')"
    got="$(printf '%s\n' "$output" | sed -n "s/^agent-sandbox: pinned, on the way to a declared path or its source (the role cannot rename, remove or replace them): //p" | tr ',' '\n' | sed 's/^ *//' | sort | paste -sd' ')"
    [ "$got" = "$want" ] || {
      echo "$role: pinned [$got], expected [$want]" >&2
      return 1
    }
  done
}

# ask ANSWERS -- `asb --trust` in the project, a person at a terminal typing ANSWERS
ask() {
  engine_cmd
  # shellcheck disable=SC2016 # the shell's own
  run bash -c 'cd "$1" && exec "${@:2}"' _ "$PROJ" "$REPO_ROOT/tests/helpers/person.py" "$1" env -i HOME="$H/home" PATH="$H/bin:/usr/bin:/bin" "${ENGINE_CMD[@]}" --trust
}

@test "a read-only file two levels down in a read-write project: exactly the two directories on its way are pinned, before it; what is directly in the project, in a read-only or a copy-on-write one: none; nor anything under native" {
  in_project
  mkdir -p "$PROJ/a/b" "$PROJ/d"
  touch "$PROJ/a/b/f.md" "$PROJ/top.md"
  run_engine AGENT_SANDBOX_NET=none -- asb --connect './a/b/f.md = read-only' claude --version
  [ "$status" -eq 0 ]
  [[ "$output" == *"pinned, on the way to a declared path or its source (the role cannot rename, remove or replace them): ./a, ./a/b"* ]]
  local i words=" ${ARGV[*]} " p="$PROJ"
  [[ "$words" == *" --bind $p $p "*" --bind $p/a $p/a --bind $p/a/b $p/a/b --ro-bind $p/a/b/f.md $p/a/b/f.md "* ]]
  local -a none=("--connect|./top.md = read-only" "--connect|project = read-only|--connect|./a/b/f.md = read-only|--connect|./d/ = read-write"
    "--connect|project = copy-on-write|--connect|./a/b/f.md = read-only" "--connect|./b/ = own|--connect|./d/ = read-write" "--preset|native|--connect|./a/b/f.md = read-only")
  local -a line=()
  for i in "${none[@]}"; do
    IFS='|' read -r -a line <<<"$i"
    TEST_PRESET="$([[ "$i" == *native* ]] || echo shared)" run_engine AGENT_SANDBOX_NET=none -- asb "${line[@]}" claude --version
    [ "$status" -eq 0 ] && [[ "$output" != *"pinned, on the way"* && " ${ARGV[*]} " != *" --bind $p/a "* ]] || {
      echo "$i: $output" >&2
      return 1
    }
  done
}

@test "a launch asks the package once about its mounts, whatever they are, and bwrap has no source that was judged by its name" {
  in_project
  mkdir -p "$PROJ/a/b" "$H/home/out"
  ln -s "$H/home/out" "$PROJ/l"
  local py="$H/home/.local/share/agent-sandbox/python-env/current/env/bin/python3"
  # shellcheck disable=SC2016 # the stub's own
  printf '#!/bin/bash\n[[ "$2" != mounts ]] || echo asked >>%q\nexec %q -I -S "$@"\n' "$H/asked" "$py" >"$H/counts"
  chmod +x "$H/counts"
  # shellcheck disable=SC2034 # read by engine_cmd (common.bash)
  AGENT_SANDBOX_TEST_PYTHON="$H/counts"
  local -a on=(AGENT_SANDBOX_NET=none BWRAP_WORDS="$H/words" -- asb --connect './a/b/ = copy' --connect './l/ = read-only outside:~/out' --connect './n/ = own' claude --version)
  run_engine "${on[@]}"
  [ "$status" -eq 0 ] && [ "$(wc -l <"$H/asked")" -eq 1 ]
  local w
  for w in "$PROJ" "$PROJ/a" "$PROJ/a/b" "$H/home/out"; do # the project, a pin, a store's place, where a link leads
    grep -qx -- "--\(ro-\)\?bind-fd $w" "$H/words"
    run ! grep -qx -- "--\(ro-\)\?bind $w" "$H/words"
  done
}

@test "links: a declared path that is a link and takes another sandbox's store asks nothing: launched, and nothing to review" {
  in_project
  mkdir -p "$H/home/out/d"
  ln -s "$H/home/out/d" "$PROJ/l"
  run_engine AGENT_SANDBOX_NET=none -- asb --role b claude --version </dev/null
  [ "$status" -eq 0 ]
  # role b's store at that path, by its record
  local b
  b="$(echo "$H"/home/.local/state/agent-sandbox/claude/*/b)"
  mkdir -p "$b/store/l"
  printf 'l\town\t%s\t%s\n' "$PROJ/l" "$b/store/l" >>"$b/record.tsv"
  run_engine AGENT_SANDBOX_NET=none -- asb --role a --connect './l/ = read-only sandbox:@b' claude --version </dev/null
  [ "$status" -eq 0 ] || {
    echo "$output" >&2
    return 1
  }
  argv_has --ro-bind "$b/store/l" "$H/home/out/d"
  ask 'n\n'
  [[ "$output" != *"$PROJ/l = read-only"* ]]
}

@test "links: under a home that is a link, a source through a link to what the role already sees asks nothing" {
  in_project
  mkdir -p "$H/home/.claude/skills/realdir"
  echo HOST >"$H/home/.claude/skills/realdir/n.md"
  ln -s realdir "$H/home/.claude/skills/l"
  mv "$H/home" "$H/really"
  ln -s really "$H/home"
  # shellcheck disable=SC2088 # the declaration's own ~, the engine's to expand
  run_engine AGENT_SANDBOX_NET=none -- asb --connect './cfg/n.md = read-only outside:~/.claude/skills/l/n.md' claude --version </dev/null
  [ "$status" -eq 0 ]
  argv_has --ro-bind "$H/really/.claude/skills/realdir/n.md" "$PROJ/cfg/n.md"
}

@test "a join-scoped path declaration's source is a declared source: fixed where a read-write mount shows it; through a link, asked about only where it leads outside the view (copy, seed-only, copy-on-write)" {
  make_harness
  mkdir -p "$H/home/store/real"
  printf 'R\n' >"$H/home/store/real/r"
  local m
  for m in copy seed-only copy-on-write; do
    # shellcheck disable=SC2088 # the declaration's own ~, the engine's to expand
    run_engine AGENT_SANDBOX_NET=none -- asb --connect '~/store/ = read-write' --connect "./x/d/ = $m join-scoped outside:~/store/real/" claude --version
    [ "$status" -eq 0 ]
    # shellcheck disable=SC2088 # the message's own ~
    [[ "$output" == *"pinned, on the way to a declared path or its source (the role cannot rename, remove or replace them): "*"~/store/real"* ]] || {
      echo "$m: $output" >&2
      return 1
    }
  done
  # a link to what the role sees already (~/store/realdir, read-write): ordinary content
  mv "$H/home/store/real" "$H/home/store/realdir"
  ln -s realdir "$H/home/store/real"
  for m in copy seed-only copy-on-write; do
    # shellcheck disable=SC2088 # the declaration's own ~, the engine's to expand
    run_engine AGENT_SANDBOX_NET=none -- asb --connect '~/store/ = read-write' --connect "./x/d/ = $m join-scoped outside:~/store/real/" claude --version
    [ "$status" -eq 0 ] || {
      echo "$m: $output" >&2
      return 1
    }
  done
  # a link to what it does not see: the implied declaration, refused without a terminal
  mkdir -p "$H/home/ext"
  rm "$H/home/store/real"
  ln -s ../ext "$H/home/store/real"
  for m in copy seed-only copy-on-write; do
    # shellcheck disable=SC2088 # the declaration's own ~, the engine's to expand
    run_engine AGENT_SANDBOX_NET=none -- asb --connect '~/store/ = read-write' --connect "./x/d/ = $m join-scoped outside:~/store/real/" claude --version
    [ "$status" -ne 0 ] || {
      echo "$m launched: $output" >&2
      return 1
    }
    [[ "$output" == *"to ~/ext, which is outside the role's view: it stands for '"*"/proj/x/d = $m outside:~/ext'"* ]]
  done
}

@test "launches through the engine: an outside: naming the declaration's own host path, directly or through a link, is a declaration at its own path: pinned as without outside:" {
  make_harness
  local proj
  proj="$(cd "$H/proj" && pwd -P)"
  mkdir -p "$proj/a/b"
  printf 'HOST\n' >"$proj/a/b/f.md"
  ln -s "$proj" "$H/home/wl"
  local src
  # shellcheck disable=SC2088 # the declaration's own ~, the engine's to expand
  for src in "$proj" "~/wl"; do
    run_engine AGENT_SANDBOX_NET=none -- asb --connect "./a/b/f.md = read-only outside:$src/a/b/f.md" claude --version
    [ "$status" -eq 0 ]
    [[ "$output" == *"pinned, on the way to a declared path or its source (the role cannot rename, remove or replace them): ./a, ./a/b"* ]] || {
      echo "read-only outside:$src: $output" >&2
      return 1
    }
    run_engine AGENT_SANDBOX_NET=none -- asb --connect "./a/b/ = copy outside:$src/a/b/" claude --version
    [ "$status" -eq 0 ] || {
      echo "$src: $output" >&2
      false
    }
    [[ "$output" == *"pinned, on the way to a declared path or its source (the role cannot rename, remove or replace them): ./a"* ]] || {
      echo "copy outside:$src: $output" >&2
      return 1
    }
  done
}

@test "R1 through the engine: a channel whose source the profile relocates is a declared source -- fixed where a read-write mount shows it; through a link outside the view, the implied declaration is refused without a terminal, in every mode" {
  make_harness
  mkdir -p "$H/profiles/relo"
  cp "$REPO_ROOT/tests/helpers/probe-profile.sh" "$H/profiles/relo/profile.sh"
  # the probe's channel, elsewhere outside, and without its `links:yes`: added below
  printf '[agent]\ncommand = probe\n[channel:extra]\n~/.probe/extra/ = outside:~/alt/extra\n' >"$H/profiles/relo/agent-sandbox"
  printf '#!/usr/bin/env bash\nexit 0\n' >"$H/bin/probe"
  chmod +x "$H/bin/probe"
  mkdir -p "$H/home/alt/extra" "$H/home/.probe/extra"
  local m
  for m in copy copy-on-write seed-only read-only read-write; do
    # shellcheck disable=SC2088 # the declaration's own ~, the engine's to expand
    run_engine AGENT_SANDBOX_NET=none AGENT_SANDBOX_PROFILE_DIR="$H/profiles" -- asb --profile relo \
      --connect '~/alt/ = read-write' --connect "extra = $m" --exec true
    [ "$status" -eq 0 ]
    # shellcheck disable=SC2088 # the message's own ~
    [[ "$output" == *"pinned, on the way to a declared path or its source (the role cannot rename, remove or replace them): "*"~/alt/extra"* ]] || {
      echo "$m: $output" >&2
      return 1
    }
  done
  mkdir -p "$H/home/ext"
  rm -r "$H/home/alt/extra"
  ln -s ../ext "$H/home/alt/extra"
  for m in copy copy-on-write seed-only read-only read-write; do
    # shellcheck disable=SC2088 # the declaration's own ~, the engine's to expand
    run_engine AGENT_SANDBOX_NET=none AGENT_SANDBOX_PROFILE_DIR="$H/profiles" -- asb --profile relo \
      --connect '~/alt/ = read-write' --connect "extra = $m" --exec true
    [ "$status" -ne 0 ] || {
      echo "$m launched: $output" >&2
      return 1
    }
    # the probe profile's channel path has no `links:yes`: through a link it is refused (C)
    [[ "$output" == *"~/alt/extra (the extra channel's source) is reached through the symbolic link ~/alt/extra -> ../ext, and this location is not supported through a symbolic link"*"github.com/pearu/agent-sandbox/issues"* ]]
  done
  # with `links:yes` it is the implied declaration, refused without a terminal
  sed -i '/outside:/s/$/ links:yes/' "$H/profiles/relo/agent-sandbox"
  for m in copy read-write; do
    # shellcheck disable=SC2088 # the declaration's own ~, the engine's to expand
    run_engine AGENT_SANDBOX_NET=none AGENT_SANDBOX_PROFILE_DIR="$H/profiles" -- asb --profile relo \
      --connect '~/alt/ = read-write' --connect "extra = $m" --exec true
    [ "$status" -ne 0 ]
    [[ "$output" == *"to ~/ext, which is outside the role's view: it stands for '~/.probe/extra = $m outside:~/ext'"* ]]
  done
}

@test "R1 through the engine: a declared path's directory is fixed in every mode, its source elsewhere or not" {
  make_harness
  local proj
  proj="$(cd "$H/proj" && pwd -P)"
  mkdir -p "$proj/a/data" "$H/home/big"
  printf 'HOST\n' >"$proj/a/data/f"
  printf 'BIG\n' >"$H/home/big/f"
  local m
  for m in "read-only outside:~/big/" "read-write outside:~/big/" "copy outside:~/big/" "copy-on-write outside:~/big/" \
    "seed-only outside:~/big/" read-only read-write own copy; do
    run_engine AGENT_SANDBOX_NET=none -- asb --connect "./a/data/ = $m" claude --version
    [ "$status" -eq 0 ]
    [[ "$output" == *"pinned, on the way to a declared path or its source (the role cannot rename, remove or replace them): ./a"* ]] || {
      echo "$m: $output" >&2
      return 1
    }
  done
}

@test "a launch through a link: to what the role sees, launched with the mount at the target; outside the view, refused once without a terminal, bwrap never run; approved by --trust, launched" {
  make_harness
  local proj
  proj="$(cd "$H/proj" && pwd -P)"
  mkdir -p "$proj/real/b" "$H/ext/b"
  touch "$proj/real/b/f.md" "$H/ext/b/f.md"
  ln -s real "$proj/lnk"
  run_engine AGENT_SANDBOX_NET=none -- asb --connect './lnk/b/f.md = read-only' claude --version
  [ "$status" -eq 0 ]
  # the target is in the role's view: no question; the declaration keeps its mount, at
  # the target's own path, read-only
  run argv_has --ro-bind "$proj/real/b/f.md" "$proj/real/b/f.md"
  [ "$status" -eq 0 ]
  rm "$proj/lnk"
  ln -s "$H/ext" "$proj/lnk"
  run_engine AGENT_SANDBOX_NET=none -- asb --connect './lnk/b/f.md = read-only' claude --version
  [ "$status" -ne 0 ]
  [ "$(printf '%s\n' "$output" | grep -c "is reached through a symbolic link ($proj/lnk -> $H/ext)")" -eq 1 ]
  [ ! -s "$H/argv" ]
  run_engine_tty 'y\ny\n' AGENT_SANDBOX_NET=none -- asb --trust # one question per link
  [ "$status" -eq 0 ]
  # the link itself, in the project (the scan's), asked first; approved read-write, it
  # covers the declaration's path through it, which is then not asked (#409)
  [ "$(printf '%s\n' "$output" | grep -c 'approve this link for')" -eq 1 ]
  [[ "$output" == *"/proj/lnk = read-write outside:"*"/ext"* ]]
  [[ "$output" == *"/proj/lnk/b/f.md = read-only outside:"*"/ext/b/f.md: within "*"/proj/lnk, approved; not asked."* ]]
  run_engine AGENT_SANDBOX_NET=none -- asb --connect './lnk/b/f.md = read-only' claude --version
  [ "$status" -eq 0 ]
  argv_has --ro-bind "$(cd "$H/ext" && pwd -P)/b/f.md" "$(cd "$H/ext" && pwd -P)/b/f.md"
}

@test "the keeper's record of single-file mounts reads a pinned directory as read-write: the Supervisor's purpose file, on its real option list (#389)" {
  model roles
  run_engine AGENT_SANDBOX_NET=none -- asb --role supervisor claude --version
  [ "$status" -eq 0 ]
  argv_has --bind "$PROJ/.asb/roles" "$PROJ/.asb/roles" # the pin sits between
  local -a opts=()
  local w
  for w in "${ARGV[@]}"; do
    [[ "$w" == -- ]] && break
    opts+=("$w")
  done
  local rec
  rec="$(bash -c 'source "$1"; shift; _as_keeper_binds "$@" | tr "\0" "|"' _ "$ENGINE" "${opts[@]}")"
  [[ "$rec" == *"rw|ro|y|$PROJ/.asb/roles/supervisor.md|"* ]]
}

@test "the roles model: the Supervisor and the setup role get .asb and .asb/roles pinned; the read-only-project roles none" {
  model roles
  pinned supervisor .asb .asb/roles
  local i j
  i="$(argv_index "$PROJ/.asb")"
  j="$(argv_index "$PROJ/.asb/coord")"
  ((i < j)) # .asb before every bind beneath it
  pinned setup .asb .asb/roles
  pinned implementer-1
  pinned reviewer-1
  pinned planner-1
  pinned gate
}

@test "the github model: its setup role gets .asb and .asb/roles pinned; the copy-on-write roles and the default none" {
  model github
  pinned gh-setup .asb .asb/roles
  pinned gh-review-1
  pinned gh-triage-1
  pinned gh-fix-1
  pinned default
}

@test "the market model: its role gets .asb and .asb/roles pinned; the default none" {
  model market
  pinned market-1 .asb .asb/roles
  pinned default
}

@test "where ~/.claude/cache/changelog.md exists, every role of the roles model gets ~/.claude/cache pinned too (its changelog channel's store inside the read-write base)" {
  cache_pins roles supervisor=./.asb,./.asb/roles setup=./.asb,./.asb/roles implementer-1= reviewer-1= planner-1= gate=
}

@test "where ~/.claude/cache/changelog.md exists, the github roles get ~/.claude/cache pinned too" {
  cache_pins github gh-setup=./.asb,./.asb/roles gh-review-1= gh-triage-1= gh-fix-1= default=
}

@test "where ~/.claude/cache/changelog.md exists, the market role gets ~/.claude/cache pinned too" {
  cache_pins market market-1=./.asb,./.asb/roles default=
}

@test "the roles model under its own preset, without ~/.claude/cache/changelog.md: each role's pins exact, nothing refused" {
  NOCACHE=1 cache_pins roles supervisor=./.asb,./.asb/roles setup=./.asb,./.asb/roles implementer-1= reviewer-1= planner-1= gate=
}

@test "the roles model under its own preset, under a linked \$HOME (a symbolic link to the home), with the changelog: each role's pins exact, nothing refused" {
  HLINK=1 cache_pins roles supervisor=./.asb,./.asb/roles setup=./.asb,./.asb/roles implementer-1= reviewer-1= planner-1= gate=
}

@test "the roles model under its own preset, under a linked \$HOME, without the changelog: each role's pins exact, nothing refused" {
  HLINK=1 NOCACHE=1 cache_pins roles supervisor=./.asb,./.asb/roles setup=./.asb,./.asb/roles implementer-1= reviewer-1= planner-1= gate=
}

@test "the github model under its own preset, without ~/.claude/cache/changelog.md: each role's pins exact, nothing refused" {
  NOCACHE=1 cache_pins github gh-setup=./.asb,./.asb/roles gh-review-1= gh-triage-1= gh-fix-1= default=
}

@test "the github model under its own preset, under a linked \$HOME (a symbolic link to the home), with the changelog: each role's pins exact, nothing refused" {
  HLINK=1 cache_pins github gh-setup=./.asb,./.asb/roles gh-review-1= gh-triage-1= gh-fix-1= default=
}

@test "the github model under its own preset, under a linked \$HOME, without the changelog: each role's pins exact, nothing refused" {
  HLINK=1 NOCACHE=1 cache_pins github gh-setup=./.asb,./.asb/roles gh-review-1= gh-triage-1= gh-fix-1= default=
}

@test "the market model under its own preset, without ~/.claude/cache/changelog.md: each role's pins exact, nothing refused" {
  NOCACHE=1 cache_pins market market-1=./.asb,./.asb/roles default=
}

@test "the market model under its own preset, under a linked \$HOME (a symbolic link to the home), with the changelog: each role's pins exact, nothing refused" {
  HLINK=1 cache_pins market market-1=./.asb,./.asb/roles default=
}

@test "the market model under its own preset, under a linked \$HOME, without the changelog: each role's pins exact, nothing refused" {
  HLINK=1 NOCACHE=1 cache_pins market market-1=./.asb,./.asb/roles default=
}

@test "links: a path declared in a declared directory that is a link is named and asked about by itself, with its own mode; a no to it refuses the launch, and a parent's mode grants it where it is no wider" {
  in_project
  mkdir -p "$H/home/out/d"
  ln -s "$H/home/out" "$PROJ/p"
  local -a on=(AGENT_SANDBOX_NET=none -- asb --connect './p/ = read-only' --connect './p/d/ = read-write' claude --version)
  run_engine "${on[@]}" </dev/null
  [ "$status" -eq 1 ] && [ ! -s "$H/argv" ]
  [[ "$output" == *"it stands for '$PROJ/p = read-only outside:~/out'"*"it stands for '$PROJ/p/d = read-write outside:~/out/d'"* ]]
  ask 'y\nn\n'
  [ "$(grep -c 'approve this link for' <<<"$output")" -eq 2 ]
  run_engine "${on[@]}" </dev/null
  [ "$status" -eq 1 ] && [ ! -s "$H/argv" ]
  [[ "$output" != *"'$PROJ/p = "* && "$output" == *"it stands for '$PROJ/p/d = read-write outside:~/out/d'"* ]]
  run_engine AGENT_SANDBOX_NET=none -- asb --connect './p/ = read-only' --connect './p/d/ = read-only' claude --version
  [ "$status" -eq 0 ]
  run_engine "${on[@]}" </dev/null # which leaves its own view for the review
  [ "$status" -eq 1 ]
  ask 'y\n'
  run_engine "${on[@]}" </dev/null
  [ "$status" -eq 0 ]
  argv_has --bind "$H/home/out/d" "$H/home/out/d" # where the link leads, as the path above it
}

@test "links: a declared path that is a link of its own, in a declared directory that is one, is its parent's to grant, whatever its name, or asked about by itself" {
  in_project
  local text mode
  mkdir -p "$H/home/out"
  ln -s "$H/home/out" "$PROJ/p"
  for text in xy 'x -> y' 'x ; y'; do
    mkdir "$H/home/out/$text"
    ln -sfn "$text" "$H/home/out/c"
    for mode in read-write read-only; do
      local -a on=(AGENT_SANDBOX_NET=none -- asb --connect "./p/ = $mode" --connect './p/c/ = read-only' claude --version)
      run_engine "${on[@]}" </dev/null
      [ "$status" -eq 1 ] && [ ! -s "$H/argv" ]
      ask 'y\nn\n'
      [ "$(grep -c 'approve this link for' <<<"$output")" -eq 1 ]
      run_engine "${on[@]}" </dev/null
      [ "$status" -eq 0 ] || {
        echo "$text, $mode: $output" >&2
        return 1
      }
      argv_has --ro-bind "$H/home/out/$text" "$H/home/out/$text"
      run_engine "${on[@]}" </dev/null # and the one after it
      [ "$status" -eq 0 ]
      rm "$H/home/.config/agent-sandbox/trust/"*.links
      : >"$H/argv"
    done
  done
  # wider than its parent: its own question; one whose text cannot be on record is said to have none
  local -a on=(AGENT_SANDBOX_NET=none -- asb --connect './p/ = read-only' --connect './p/c/ = read-write' claude --version)
  run_engine "${on[@]}" </dev/null
  ask 'y\nn\n'
  run_engine "${on[@]}" </dev/null
  [ "$status" -eq 1 ] && [ ! -s "$H/argv" ]
  [[ "$output" == *"$PROJ/p/c: a symbolic link on its way has in its name or its text"* ]]
  ln -sfn xy "$H/home/out/c"
  run_engine "${on[@]}" </dev/null
  [ "$status" -eq 1 ] && [[ "$output" == *"it stands for '$PROJ/p/c = read-write outside:~/out/xy'"* ]]
  ask 'y\n'
  run_engine "${on[@]}" </dev/null
  [ "$status" -eq 0 ]
  argv_has --bind "$H/home/out/xy" "$H/home/out/xy"
}

@test "links: a session that joins reads a source through a link that was made since only where that link is approved, or leads to what the role sees" {
  in_project
  mkdir -p "$H/home/store/real/in" "$H/home/seen/in" "$H/home/priv/in" "$H/home/out/in"
  echo mine >"$H/home/priv/in/letter"
  echo ours >"$H/home/out/in/letter"
  # what a join's store has, by a join that only looks
  cat >"$H/bin/look.py" <<PY
import subprocess
open("$H/look", "w").write(subprocess.run(["grep", "-rh", ".", "$H/home/.local/state/agent-sandbox", "--include=letter"], capture_output=True, text=True).stdout)
PY
  # shellcheck disable=SC2088 # the declaration's own ~, the engine's to expand
  local -a on=(AGENT_SANDBOX_NET=none -- asb --connect '~/store/ = read-write' --connect '~/seen/ = read-only' --connect './x/ = copy join-scoped outside:~/store/real/in/' claude --version)
  engine_bg "${on[@]}"
  rm -r "$H/home/store/real"
  # its text has a line of the record in it, between two line breaks: one value, and not that line's
  ln -s "$H/home/out" "$PROJ/ok"
  local rec text up
  rec="$H/home/.config/agent-sandbox/trust/$(printf '%s' "$PROJ" | sha256sum | cut -d' ' -f1).links"
  printf '%s\t%s\t%s\tdir\tread-write\n' "$PROJ/ok" "$PROJ/ok -> $H/home/out" "$H/home/out" >"$rec"
  text="$(printf 'a\n%s -> %s\t%s\nb' "$PROJ/ok" "$H/home/out" "$H/home/out")"
  mkdir -p "$H/home/store/$text"
  up="$(tr -cd / <<<"$text" | sed 's,/,../,g')../../"
  local -a joins=(AGENT_SANDBOX_JOIN="$H/bin/look.py" "${on[@]}")
  local to
  for to in "$H/home/priv" "$text/${up}priv"; do
    ln -s "$to" "$H/home/store/real"
    [ -e "$H/home/store/real/in/letter" ]
    run_engine "${joins[@]}"
    [ "$status" -eq 1 ] && [ ! -e "$H/look" ]
    [[ "$output" == *"its source is reached through a symbolic link"*"new or changed since the launch this joins, and a join cannot ask"* ]]
    rm "$H/home/store/real"
  done
  # to what the role sees; and one that is approved, whose text is read where it leads
  ln -s ../seen "$H/home/store/real"
  run_engine "${joins[@]}"
  [ "$status" -eq 0 ]
  ln -sfn ../out "$H/home/store/real"
  run_engine "${joins[@]}"
  [ "$status" -eq 1 ]
  printf '%s\t%s\t%s\tdir\tcopy\n' "$PROJ/x" "$H/home/store/real -> ../out" "$H/home/out/in" >>"$rec"
  run_engine "${joins[@]}"
  [ "$status" -eq 0 ] && [ "$(cat "$H/look")" = ours ]
  # where the source is the link itself, what it leads to is copied, and no link
  rm "$H/look" "$H/home/store/real"
  mkdir "$H/home/store/real"
  ln -s ../../out/in "$H/home/store/real/in"
  printf '%s\t%s\t%s\tdir\tcopy\n' "$PROJ/x" "$H/home/store/real/in -> ../../out/in" "$H/home/out/in" >>"$rec"
  run_engine "${joins[@]}"
  [ "$status" -eq 0 ]
  [ "$(cat "$H/look")" = ours ]
  release_bg
}
