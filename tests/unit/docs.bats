#!/usr/bin/env bats
# The README's "Knobs and flags" table against the engine, both directions:
# nothing the engine offers is undocumented, and nothing documented has gone.
# Stale documentation has bitten this project more than once (a "there is no
# seccomp filter" line outliving seccomp, resolved items left under "open design
# questions"), and this table is the one place that claims to list every setting.
#
# The engine is the source of truth. A knob counts as user-facing when the engine
# READS it as `${AGENT_SANDBOX_...}`; variables the engine SETS for profiles
# (AGENT_SANDBOX_ENGINE, AGENT_SANDBOX_PROFILE) are not settings and never match.

setup() {
  load "$BATS_TEST_DIRNAME/../helpers/common"
  README="$REPO_ROOT/README.md"
  # the section, and just its table rows (prose mentions --help, which is the
  # agent's flag, not an engine flag)
  SECTION="$(awk '/^## Knobs and flags$/,/^## Documentation$/' "$README")"
  TABLE="$(grep '^|' <<<"$SECTION")"
}

# ---- the engine's side ----
code_flags() { # engine flags, from the argument parser only
  awk '/---- engine flags \(must precede/,/^      \*\) break ;;/' "$ENGINE" \
    | grep -oE '^      --[a-z-]+( \| --[a-z-]+)*\)' | tr -d ' )' | tr '|' '\n' | sort -u
}
code_env() { # variables the engine and its profiles read from the environment
  grep -ohE '\$\{AGENT_SANDBOX_[A-Z_]+' "$ENGINE" "$REPO_ROOT"/profiles/*.sh | sed 's/.*{//' | sort -u
}
code_sections() { # supported .agent-sandbox sections
  # The sections the parser ACTS on: arms of the section dispatch (4-space
  # indent, inside _as_dotfile_line) that have a body. `ssh) ;;` and `*) ;;`
  # have none -- [ssh] is recognised and refused at the header, and the header
  # case also names knob-only sections -- so a bare `;;` arm is not a setting.
  # Read this way the list survives renames and reordering.
  #
  # The profile-named section is invisible here on purpose: its arm is
  # `"$profile")`, whose name is a runtime value, so there is no static list to
  # read. Its keys are checked against the shipping profile instead, in the
  # `[claude]` test below.
  awk '/^_as_dotfile_line\(\) \{/,/^\}$/' "$ENGINE" \
    | awk '/^    [a-z-]+\)/ {
        arm = $0; sub(/^ +/, "", arm)
        name = arm; sub(/\).*/, "", name)
        rest = arm; sub(/^[a-z-]+\)/, "", rest); gsub(/[ \t]/, "", rest)
        if (rest != ";;") print name
      }' | sort -u
}
code_keys() { # key = value names inside section $1 (minus the section's own arm)
  awk "/^    $1\)\$/,/^      ;;\$/" "$ENGINE" \
    | grep -oE '^\s+[a-z-]+\)' | tr -d ' )' | grep -vxF "$1" | sort -u
}

# Every extraction must find a plausible number of items. Without this a regex
# that stops matching (a reformat, a rename) makes the comparisons run over an
# empty list and the tests pass while checking nothing.
enough() { # enough NAME MIN < items
  local name="$1" min="$2" n
  n=$(grep -c . || true)
  [ "$n" -ge "$min" ] || {
    echo "extraction '$name' found only $n items (expected >= $min): the engine's shape changed and this test is no longer reading it"
    false
  }
}

# ---- the README's side ----
readme_flags() { grep -oE '`--[a-z-]+' <<<"$TABLE" | tr -d '`' | sort -u; }
readme_env() { grep -oE 'AGENT_SANDBOX_[A-Z_]+' <<<"$SECTION" | sort -u; }
# The dot-file column (the third of four) only. Searching a whole row for
# "[section]" gives false passes: the last column carries markdown links, and a
# link label like ([seccomp](components/seccomp/README.md)) satisfies a search
# for [seccomp] while the dot-file column says "no such setting".
readme_dotfile_col() {
  awk -F'|' 'NF >= 6 { print $4 }' <<<"$TABLE"
}

# fail_missing LABEL WHERE < list-of-items-not-found
fail_missing() {
  local label="$1" where="$2" items
  items="$(cat)"
  [ -z "$items" ] || {
    echo "$label not $where:"
    printf '  %s\n' "${items//$'\n'/$'\n'  }"
    false
  }
}

@test "README knobs: every engine flag is in the table, and the table invents none" {
  code_flags | enough code_flags 8
  fail_missing "engine flags" "documented in README's table" < <(
    for f in $(code_flags); do grep -qF -- "\`$f" <<<"$TABLE" || echo "$f"; done
  )
  fail_missing "flags the table documents" "engine flags any more" < <(
    comm -23 <(readme_flags) <(code_flags)
  )
}

@test "README knobs: every environment variable the engine reads is documented, and none is stale" {
  code_env | enough code_env 10
  fail_missing "AGENT_SANDBOX_* the engine reads" "documented in README's knobs section" < <(
    comm -23 <(code_env) <(readme_env)
  )
  fail_missing "AGENT_SANDBOX_* the README documents" "read by the engine" < <(
    comm -13 <(code_env) <(readme_env)
  )
}

@test "README knobs: every .agent-sandbox section and key is in the table" {
  code_sections | enough code_sections 5
  code_keys conda | enough "code_keys conda" 2
  code_keys net | enough "code_keys net" 2
  local col
  col="$(readme_dotfile_col)"
  enough readme_dotfile_col 5 <<<"$col"
  fail_missing ".agent-sandbox sections" "documented in README's dot-file column" < <(
    # a section always written with a name, [channel:<name>], is documented that way
    for s in $(code_sections); do grep -qF -e "[$s]" -e "[$s:" <<<"$col" || echo "[$s]"; done
  )
  # Every section that takes `key = value` lines, derived rather than listed, so
  # a new one is not silently exempt from the key check.
  local sec key
  fail_missing ".agent-sandbox keys" "documented in README's dot-file column" < <(
    for sec in $(code_sections); do
      for key in $(code_keys "$sec"); do
        grep -qF -- "[$sec] $key" <<<"$col" || echo "[$sec] $key"
      done
    done
  )
}

# The keys of the profile-named section, from the profile that defines them: it
# declares them in a profile_dotfile_keys=(...) array, which the engine reads to honour
# them (hide) and to warn of an unknown key.
profile_dotfile_keys() {
  sed -n 's/^profile_dotfile_keys=(\(.*\))/\1/p' "$REPO_ROOT/profiles/claude/profile.sh" \
    | tr ' ' '\n' | grep . | sort -u
}

@test "README knobs: every [claude] key the profile reads is in the table" {
  # This section cannot be derived from the engine (see code_sections), so
  # without this test a new [claude] key would be exempt from the drift check
  # that covers every other setting.
  profile_dotfile_keys | enough profile_dotfile_keys 1
  local col key
  col="$(readme_dotfile_col)"
  fail_missing "[claude] keys" "documented in README's dot-file column" < <(
    for key in $(profile_dotfile_keys); do
      grep -qF -- "[claude] $key" <<<"$col" || echo "[claude] $key"
    done
  )
  # and in the two places that explain a section rather than list it: config.md
  # writes a key as `key = ...` in prose, the example file as a commented line.
  fail_missing "[claude] keys" "explained in docs/config.md" < <(
    for key in $(profile_dotfile_keys); do
      grep -qF -- "\`$key = " "$REPO_ROOT/docs/config.md" || echo "$key"
    done
  )
  fail_missing "[claude] keys" "shown in docs/agent-sandbox.example" < <(
    for key in $(profile_dotfile_keys); do
      grep -qE "^#$key = " "$REPO_ROOT/docs/agent-sandbox.example" || echo "$key"
    done
  )
}

@test "README knobs: the table is well formed (four columns, a row per setting)" {
  local rows body
  rows=$(wc -l <<<"$TABLE")
  [ "$rows" -ge 10 ] # header + separator + the settings
  # every row has exactly four cells; an escaped \| inside a cell is not a divider
  body=$(awk -F'|' 'NF != 6 {print NR": "$0}' <<<"${TABLE//\\|/}")
  [ -z "$body" ] || {
    echo "rows without four cells:"
    echo "$body"
    false
  }
}

@test "seccomp default: the engine, its --help, and every shipped doc agree it is on" {
  # F3: five docs (plus two install.sh messages the reviewer missed) had drifted
  # to "opt-in / off by default" after #28 flipped it on. This pins all three
  # sources to each other so they cannot part again silently.

  # the code default, from the parameter expansion the engine actually uses
  local code_default
  code_default="$(grep -oE '_knob_seccomp:-[a-z]+' "$ENGINE" | head -1 | sed 's/.*:-//')"
  [ "$code_default" = on ]

  # the engine's own --help must state the same default
  grep -qE 'AGENT_SANDBOX_SECCOMP=on\|off .*default: on\)' "$ENGINE"
  run ! grep -qE 'AGENT_SANDBOX_SECCOMP.*default: off' "$ENGINE"

  # No shipped file may call it opt-in or off-by-default (unrelated "port
  # opt-ins" is fine; these patterns are seccomp-scoped). The first version of
  # this check listed four files by hand and missed two more:
  # docs/agent-sandbox.example, the file people copy, still said "Default:
  # off", and the engine's own comments still explained why `mode = off` was a
  # no-op. So the list is derived now -- every shipped file that mentions
  # seccomp at all -- rather than typed out and forgotten.
  # CHANGELOG.md is excluded: it is a record of what was true when, and the
  # entry saying the filter USED to be opt-in is correct and must stay.
  local f
  while IFS= read -r f; do
    run ! grep -qiE 'seccomp[^.]{0,40}(opt-in|off by default)' "$f"
    run ! grep -qiE '(opt-in|off by default)[^.]{0,40}seccomp' "$f"
    run ! grep -qiE 'seccomp[^.]{0,60}default[ :]+off' "$f"
    run ! grep -qiE 'built-in default off' "$f"
  done < <(git -C "$REPO_ROOT" grep -lIiE 'seccomp' -- \
    '*.md' '*.example' install.sh install.sh.in agent-sandbox \
    ':!CHANGELOG.md' ':!tests/' ':!probes/' | sed "s|^|$REPO_ROOT/|")
  # the component README title specifically (it said "(opt-in)")
  run ! grep -qi 'default-deny syscall filter (opt-in)' "$REPO_ROOT/components/seccomp/README.md"
}

@test "docs/profiles.md lists every profile hook the engine calls" {
  # The contract table says "The declarations above are the whole interface".
  # It stopped being true four hooks ago: profile_memory_scope, profile_isolate,
  # profile_briefing_args and profile_fallback_hint were added to the engine and
  # never to the table, so someone writing a second profile would not know they
  # exist. The engine is the source of truth -- it names each one in a
  # `declare -F` guard before calling it.
  local hooks
  hooks="$(grep -oE 'declare -F (profile_[a-z_]+)' "$ENGINE" | awk '{print $3}' | sort -u)"
  enough profile_hooks 5 <<<"$hooks"
  fail_missing "profile hooks the engine calls" "in docs/profiles.md's contract table" < <(
    local h
    for h in $hooks; do
      grep -qF -- "\`$h()\`" "$REPO_ROOT/docs/profiles.md" || echo "$h"
    done
  )
}

@test "docs/design.md names every path the claude profile isolates" {
  # The guarantee row lists the state that is replaced per launch. It is the
  # only place a reader can check the claim against, so an entry the profile
  # isolates and the row does not name is a guarantee nobody knows they have --
  # and, the other way round, a row naming something no longer isolated would
  # be a promise the code stopped keeping. responses.log and alerts.log were
  # missing for both reasons: added in the same release, never written down.
  local paths
  # The profile's dot-file lists them, as [agent] hide lines (#181).
  paths="$(sed -n '/^\[agent\]/,/^\[/{s/^hide[[:space:]]*=[[:space:]]*//p}' "$REPO_ROOT/profiles/claude/agent-sandbox" \
    | tr ' ' '\n' | grep . | sort -u)"
  enough profile_isolate_paths 6 <<<"$paths"
  local row
  row="$(grep -F 'Cross-session state is isolated' "$REPO_ROOT/docs/design.md")"
  [ -n "$row" ] # the guarantee row is still findable
  fail_missing "isolated paths" "named in docs/design.md's guarantee row" < <(
    local p
    for p in $paths; do grep -qF -- "$p" <<<"$row" || echo "$p"; done
  )
}

@test "the example dot-file states the defaults the engine actually uses" {
  # docs/agent-sandbox.example is the file people copy into a project, and it
  # was in no drift check at all: it said "Default: off" for seccomp long after
  # the filter became default-on. Derive each on|off default from the engine
  # and require the block that documents it to say the same word.
  local knob want block
  for knob in seccomp briefing; do
    want="$(grep -oE "_knob_${knob}:-[a-z0-9]+" "$ENGINE" | head -1 | sed 's/.*:-//')"
    [ -n "$want" ] # the engine still spells this default as a parameter default
    block="$(awk "/^# ---- ${knob}[:;,. ]/,/^#\\[${knob}\\]/" "$REPO_ROOT/docs/agent-sandbox.example")"
    [ -n "$block" ] # the block is still findable by its heading
    grep -qiE "default[ :]+.?${want}" <<<"$block" || {
      echo "docs/agent-sandbox.example does not say the [$knob] default is '$want':"
      echo "$block"
      false
    }
  done
}

# ---- the scale and the presets, as SETS ------------------------------------
#
# Added after the 0.3 rename, which found three sentences that had been wrong
# since presets landed: the engine claiming "`copy` and `cow` are not
# implemented yet", the example dot-file saying the same, and the design doc's
# own header reading "Status: proposed, not implemented". Nothing caught any of
# them, because the existing checks in this file all diff a SET OF IDENTIFIERS
# and those were prose claims with no identifier in them.
#
# These two close the part of that gap which can be closed mechanically: a mode
# or preset list is a set, so it can be diffed like the others. The claim-shaped
# half is covered by the second test, narrowly -- it only fires on a name the
# engine actually implements, so a doc may still say the terminal `none` preset
# is unbuilt, because it is.

# Every shipped doc, EXCEPT recorded study results. Those are evidence of runs that
# happened under the old vocabulary; rewriting them would falsify the record, exactly
# as probes/results/ is left alone. Scoped by listing what to skip rather than what to
# check, so a new doc is covered the day it is added -- the first version of these
# checks listed four files by hand and missed docs/connections-study.md entirely.
prose_docs() {
  local f
  for f in "$REPO_ROOT"/README.md "$REPO_ROOT"/docs/agent-sandbox.example "$REPO_ROOT"/docs/*.md; do
    case "${f##*/}" in
      leak-results-old1.md | claude-2.1-leak-results-0.2.0.md) continue ;;
    esac
    [ -f "$f" ] && printf '%s
' "$f"
  done
}

code_modes() { # the modes the engine accepts, from the validation case arm
  grep -oE '^    own \|[^)]*' "$ENGINE" | head -1 \
    | tr -d ' ' | tr '|' '\n' | sed '/^$/d' | sort -u
}
code_presets() { # the presets the engine accepts, from the resolution case arm
  {
    grep -oE '^      isolated \| inherit \| shared\)' "$ENGINE" \
      | tr -d ' )' | tr '|' '\n'
    grep -qE '^      native\)' "$ENGINE" && echo native
  } | sed '/^$/d' | sort -u
}

@test "every doc that prints the scale prints the scale the engine accepts" {
  local engine_scale doc line
  engine_scale="$(code_modes | paste -sd' ')"
  [ -n "$engine_scale" ]
  while IFS= read -r doc; do
    # any line that spells the scale out with the ordering operator, at any spacing --
    # the first version assumed single spaces and walked straight past a fenced block
    # reading `none  <  copy  <  cow  <  ro  <  live`
    while IFS= read -r line; do
      # the line's own words must be exactly the engine's five, nothing added
      # or dropped -- a doc that lists four is the drift this catches
      local got
      got="$(printf '%s' "$line" | grep -oE '\b(copy-on-write|read-only|read-write|seed-only|own|copy|none|cow|ro|live)\b' | sort -u | paste -sd' ')"
      [ "$got" = "$engine_scale" ] || {
        echo "in $doc, scale line disagrees with the engine"
        echo "  engine: $engine_scale"
        echo "  doc:    $got"
        echo "  line:   $line"
        return 1
      }
    done < <(grep -hE '(own|none)[[:space:]]*<[[:space:]]*(seed-only[[:space:]]*<[[:space:]]*)?copy[[:space:]]*<' "$doc" || true)
  done < <(prose_docs)
}

@test "no doc calls a mode or preset unimplemented when the engine implements it" {
  local names name doc hit=0
  names="$(
    code_modes
    code_presets
  )"
  while IFS= read -r doc; do
    while IFS= read -r line; do
      for name in $names; do
        # the claim and the name on one line, for a name that DOES work
        if [[ "$line" == *"\`$name\`"* ]]; then
          echo "$doc claims an implemented name is not: $line"
          hit=1
        fi
      done
    done < <(grep -hiE 'not implemented|not yet in the engine|NOT YET BUILT|refused until implemented' "$doc" || true)
  done < <(
    prose_docs
    printf '%s\n' "$REPO_ROOT/CHANGELOG.md"
  )
  [ "$hit" -eq 0 ]
}

@test ".git-blame-ignore-revs lists only full commit hashes" {
  # A short or malformed line stops a local `git blame` that reads this file
  # (git 2.56: "fatal: invalid object name") for every contributor who set
  # blame.ignoreRevsFile. A well-formed hash of no commit is skipped without a
  # word: that each hash is a commit of main is checked when it is added, since
  # CI's checkout is shallow and cannot see it.
  local revs="$REPO_ROOT/.git-blame-ignore-revs" line hit=0 n=0
  [ -f "$revs" ]
  while IFS= read -r line || [ -n "$line" ]; do
    [[ "$line" =~ ^[[:space:]]*(#|$) ]] && continue
    n=$((n + 1))
    if ! [[ "$line" =~ ^[0-9a-f]{40}$ ]]; then
      echo "not a 40-hex-digit hash: '$line'"
      hit=1
    fi
  done <"$revs"
  [ "$hit" -eq 0 ]
  [ "$n" -ge 1 ]
}
