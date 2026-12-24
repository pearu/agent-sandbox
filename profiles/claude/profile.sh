#!/usr/bin/env bash
# profiles/claude/profile.sh — agent-sandbox profile for Claude Code (the flagship).
#
# Sourced by the engine (agent-sandbox) after it has parsed its own flags,
# on the HOST, before the sandbox exists. The engine runs with
# `set -euo pipefail`; profile code is subject to it.
#
# What the profile states as data is in its dot-file beside this script,
# profiles/claude/agent-sandbox (#181): the verbs, the paths blanked every launch,
# the forwarded variables and the hosts it must reach, and its resume verb
# (`[agent] resume`, profile_resume: the words `asb --resume` puts after the agent's
# own arguments, before a `[briefing] start` text; #355), and the files that are an
# account's (`[agent] account-paths`, profile_account_paths: with an account named, the
# account's directory is bound where the base is; #355), and what starts a login
# (`[agent] login`, profile_login: the arguments `asb --agent claude --account NAME --login` runs
# on the account's directory; #355), and where the login's expiry is written
# (`[agent] account-expiry`, profile_account_expiry: FILE KEYPATH, read by --list,
# --status and the briefing; #355), and what renews the base's login (`[agent]
# login-renew`, profile_login_renew: /login; #355), and how asb installs Claude Code
# (`[agent] install`, profile_install: file; with resolve.sh, release-key.asc and the
# versions table beside it, #6). This script keeps the rest.
#
# ============================================================================
# THE PROFILE CONTRACT
# ============================================================================
#
# Variables a profile declares (all optional unless marked REQUIRED):
#
#   profile_command             on-PATH name of the agent: what the engine
#                               runs when no command is typed (a verb, --exec,
#                               `asb --profile NAME`). Defaults to the profile's
#                               file name, which is also what a typed command's
#                               basename must be to select the profile (#151).
#   profile_config_binds=(...)  host paths bound READ-WRITE into the sandbox:
#                               the agent's state and config. They must exist
#                               when the sandbox is built; create them in
#                               profile_prepare(). An entry is a path bound at
#                               itself, or SRC<TAB>DEST to bind SRC at DEST
#                               inside; a DEST under an earlier entry layers
#                               on it, so order the entries parent first.
#   profile_env_pass=(...)      environment variable NAMES forwarded into the
#                               sandbox IF set in the caller's environment, on
#                               top of the engine's own list (locale, proxy,
#                               TLS, CUDA). Also the dot-file's [env] NAME.
#   profile_env_set=(...)       NAME=VALUE pairs always set in the sandbox.
#   profile_env_refuse=(...)    NAMES a user may not forward ([env],
#                               AGENT_SANDBOX_FORWARD): refused with a
#                               message. Names in profile_env_set are refused
#                               the same way, so a forward cannot override
#                               what the profile pins.
#   profile_ro_binds=(...)      host paths bound READ-ONLY, in the grammar of
#                               profile_config_binds, applied after them (#335).
#   profile_self_contained=1    a proxy of its own for every launch, and the
#                               session directory in the role's store (#335).
#   profile_project_env_set=1   a project's [env] NAME = VALUE is set (#335).
#   profile_by_name_only=1      never the default profile of a verb (#335).
#   (docs/profiles.md says each in full; the sshd profile uses all four.)
#
# Functions a profile defines:
#
#   profile_prepare()           optional. Runs right before the sandbox is
#                               assembled; create state files here.
#   profile_session_args ARGS...
#                               optional. Sets profile_session_argv to what every
#                               invocation that runs the agent as a session
#                               carries, the briefing on or off (not --exec, not a
#                               verb); the engine puts them first. _preset (the
#                               sandbox's preset) is in scope (#6).
#   profile_effort_args LEVEL   optional. Sets profile_effort_argv to the
#                               agent's arguments that run its session at
#                               a role's effort level ([agent] effort =
#                               LEVEL in a project's file, one of low
#                               medium high xhigh max), for every launch of
#                               such a role that runs the agent as a session
#                               (not --exec, a verb, a review, nor --serve's
#                               or --summarize's own invocation: their turns
#                               are launches); called once, after the level is
#                               validated, never for `effort = -`. The engine
#                               puts them before the agent's own arguments,
#                               after the briefing's. Without it, a level is
#                               said not to be applied.
#   profile_auto_compact_args VALUE
#                               optional. Takes a role's auto-compact value
#                               ([agent] auto-compact = on, off or idle-off;
#                               off by default for every role but `default`)
#                               for the launches that take the effort level;
#                               called once, after the value is validated,
#                               never for `auto-compact = -`. The value
#                               travels with the briefing: the hook records
#                               it, and profile_briefing_args gives it to the
#                               agent; where no briefing is given, the engine
#                               says it is not applied. Without the hook, the
#                               same.
#   profile_start_args TEXT ARGS...
#                               optional. Sets profile_start_argv to the
#                               agent's arguments that run TEXT as the
#                               session's first turn ([briefing] start); the
#                               engine puts them after the agent's own ARGS.
#                               Left empty, the first turn is declined.
#   profile_serve_result FILE [CONTEXT]
#                               optional (#456). On the host, after a turn of
#                               --serve (and a failed --summarize turn): prints
#                               the turn's output from FILE, sets
#                               profile_serve_end to why it ended when that is
#                               worth saying, and may update the role's context
#                               file CONTEXT, given when its directory is the
#                               project's own. Without it, FILE is printed.
#   profile_check_notes()       optional. Prints lines --check shows for the
#                               role, after the engine's own (one per line).
#   profile_trust_notes CWD KEY=VALUE...
#                               optional. Prints lines the dot-file's review
#                               says about the project's section named after
#                               the profile (#335); "refused<TAB>TEXT" or
#                               "warning<TAB>TEXT" is always shown (#491).
#
# What the engine provides to a profile: profile_bin (the agent executable,
# resolved), AGENT_SANDBOX_ENGINE (real path of the engine file),
# AGENT_SANDBOX_PROFILE (this profile's name),
# AGENT_SANDBOX_PROFILE_DIR, _as_msg (prefixed stderr messages), and, by
# dynamic scope in profile_briefing_args, _permission_rules: a trusted
# .agent-sandbox's [permissions] rules for this launch's role, in the agent's
# own syntax, each once (a profile that reads none leaves them unapplied), and
# _watch_path: the role's `[serve:ROLE] watch` (the inbox it keeps a watcher on),
# relative to the project, empty without one and on a turn of --serve, and
# _summary_line: where the session's summary line is inside (#314), empty when the
# engine did not bind its directory (the briefing off, a keeper without it), and
# _context_path, _context_plan, _context_rescue: the role's context file (#456,
# `[briefing] context`; absolute, empty when it has none or may not write it) and its
# levels (a percent without its %, tokens; `-` for never), and _asking_path: the
# role's asking file (#485, `[briefing] asking`; absolute, empty when it has none or
# may not write it). A
# profile must not touch the engine's bwrap argument list directly -- the
# declarations above are the whole interface, so that the sandbox's isolation
# guarantees stay reviewable in one place (the engine).

# The profile_* variables below are the contract: the engine reads them after
# sourcing this file, so shellcheck sees them as unused here.
# shellcheck disable=SC2034
profile_command=claude

# Claude keeps its state in ~/.claude (sessions, OAuth/API tokens, settings), or where
# CLAUDE_CONFIG_DIR says: the profile's base, bound read-write first -- `[agent] base`
# and `base-env` in its dot-file (#175, #190). The engine sets $profile_base to it.
#
# THE CHANNEL TABLE is the dot-file's [channel:<name>] sections (#190), each path with
# its source, filter, vendor prefixes and starting template (#191), and the presets'
# rungs are its [preset:<name>] sections (#191), with the reasons beside them.

# The environment it pins and refuses is the dot-file's [env] (#177): DISABLE_AUTOUPDATER
# and the refusal of CLAUDE_CODE_PROJECT_DIR_NAME, each with its reason. CLAUDE_CONFIG_DIR
# is the engine's: `base-env`, set to the base it built (not under `native`).

# Keys this profile reads from a `[claude]` section of a project's .agent-sandbox.
# The single source of truth: the review warns on any other [claude] key (a typo
# must not silently do nothing), and the docs drift-check verifies each is
# documented. The engine reads `hide` (_as_hide_spec); profile_briefing_args reads
# `state-background` (on|off, #287). The profile's own [agent] keys
# (the verbs, in agent-sandbox beside this file) are not among them: a project's
# file may not set those.
profile_dotfile_keys=(hide state-background)

# Map a project directory to Claude Code's per-project state slug: the absolute
# path with every character outside [A-Za-z0-9-] turned into "-", one for one
# (/home/u/pro.j -> -home-u-pro-j). This must match Claude Code's own scheme, or
# the transcripts and memory channels ({slug}) bind a directory Claude Code never
# uses, while the project's own state sits elsewhere in the `projects` store --
# silently, and --continue/--resume would find nothing.
#
# Determined empirically with probes/slug-probe.sh, since the scheme is not
# documented: a project at .../Ab.c_d+e@f~g:h=i,j-k9 became
# ...-Ab-c-d-e-f-g-h-i-j-k9, so ".", "_", "+", "@", "~", ":", "=" and "," all
# convert, dashes/digits/both letter cases survive, and 21 input characters gave
# 21 output characters, so runs are not collapsed. Re-run that probe if a Claude
# Code release seems to have moved the scheme.
#
# Note the consequence, which is Claude Code's and not ours: two project paths
# differing only in a converted character (~/x.y and ~/x-y) share one slug, and
# therefore one memory directory.
#
# Long paths are truncated, which the docs do state: "For a working directory
# whose converted name exceeds 200 characters, Claude Code truncates the name to
# 200 characters and appends a hash of the full path"
# (https://code.claude.com/docs/en/sessions). Which hash is not stated; see
# _claude_path_hash. Without this the engine binds projects/<untruncated>, and
# between 201 and 255 characters that is a directory Claude Code never uses, so
# the session's transcripts and memory land outside their channels' stores;
# past 255 the name exceeds NAME_MAX, cannot be created, and the launch fails.
_claude_project_slug() {
  local conv="${1//[^A-Za-z0-9-]/-}"
  if ((${#conv} <= 200)); then
    printf '%s' "$conv"
    return 0
  fi
  printf '%s-%s' "${conv:0:200}" "$(_claude_path_hash "$1")"
}

# profile_slug DIR -- engine hook (#176): what `{slug}` expands to in the channel table
# and in a declaration, this project's name under ~/.claude/projects/.
profile_slug() { _claude_project_slug "$1"; }

# The hash Claude Code appends to a truncated project name: the 32-bit
# h = h*31 + c string hash of the ORIGINAL path, printed base36 from its
# ABSOLUTE value -- so the suffix is 1 to 6 characters, not a fixed width (the
# largest magnitude, 2147483648, is "zik0zk"). Derived from real slugs recorded
# by probes/config-dir-check.sh --matrix; both vectors are pinned as tests.
#
# Hashes bytes, under LC_ALL=C. That reproduces every measured vector, all of
# which are ASCII. A path with non-ASCII characters could differ if Claude Code
# hashes UTF-16 code units instead of bytes -- unmeasured, and it only matters
# for a path whose converted name already exceeds 200 characters. The truncation
# POINT is unaffected: conversion maps any non-ASCII character to "-", so both
# sides count the same characters.
_claude_path_hash() {
  local LC_ALL=C s="$1" n i c v h=0 out=""
  local digits=0123456789abcdefghijklmnopqrstuvwxyz
  n=${#s}
  for ((i = 0; i < n; i++)); do
    c="${s:i:1}"
    printf -v v '%d' "'$c"
    h=$(((h * 31 + (v & 0xff)) & 0xffffffff))
  done
  if ((h >= 0x80000000)); then h=$((h - 0x100000000)); fi
  if ((h < 0)); then h=$((-h)); fi
  if ((h == 0)); then
    printf '0'
    return 0
  fi
  while ((h > 0)); do
    out="${digits:$((h % 36)):1}$out"
    h=$((h / 36))
  done
  printf '%s' "$out"
}

# ~/.claude.json is NOT created when absent. Measured on 2.1.286: with none, Claude Code
# runs and writes its own; with a 0-byte one it reports the file "corrupted", backs it
# up and fails -- which is what creating one here did under `native` and `config =
# read-write`, where it is the file Claude Code reads. The seeding modes need nothing
# there: the filter seeds {"projects": {}} from a missing file, and `own` starts from
# config.json: {"hasCompletedOnboarding": true}, since on an empty file Claude Code 2.1.285
# runs its first-run onboarding, whose login step asks for a login beside valid
# credentials (measured 2026-10-12; 2.1.296 does not).
profile_prepare() {
  _claude_config_prepare || return 1
  return 0
}

# ----- the config file: the `config` channel ----------------------------------
# ~/.claude.json is app state -- onboarding, tips, caches -- plus three things that
# are per project or user-authored: the per-project entries (folder trust, allowed
# tools, MCP servers added for that project, the last opening prompt), the user-level
# mcpServers, and the account. Bound whole it was two channels at once (leak study
# rows 10 and 11): a sandboxed session read every other project's entry, and what it
# wrote reached every other session. It is now the `config` channel (see
# profile_channels above), and this is the profile's half of it.
# _claude_py SUBCOMMAND ARGS... -- run this profile's helper, profile.py beside this file:
# Claude Code's file formats, one subcommand each (see its docstring). Run by the
# engine's _as_python (docs/profiles.md): asb's own Python environment, isolated, which
# the engine checks at its start, so nothing here is written twice, once in bash for its
# absence; and AGENT_SANDBOX_TEST_PYTHON's words when set, so the coverage stage can
# trace it.
_claude_py() {
  # shellcheck disable=SC2154 # profile_home: the engine's, by dynamic scope ({profile})
  _as_python "$profile_home/profile.py" "$@"
}

# _claude_config_filter SOURCE VIEW -- the seed the seeding modes read: every top-level
# key and, of the per-project entries, only this project's. A view that cannot be made
# refuses the launch: seeding the whole file instead would hand this project every
# other project's entry, which is what the filter is for (leak study row 10).
_claude_config_filter() {
  _claude_py config-view "$1" "$2" --project "$(_as_project_dir)" && return 0
  _as_msg "config: could not make this project's view of $1; refusing rather than seeding the whole file"
  return 1
}
_claude_config_prepare() {
  # THE CONFIG FILE'S SOURCE DEPENDS ON THE BASE. With the default base, native Claude
  # Code keeps it at ~/.claude.json, which the dot-file's `outside:` relocates into the
  # base. With CLAUDE_CONFIG_DIR set, it keeps it at $CLAUDE_CONFIG_DIR/.claude.json
  # (measured: with the variable set, ~/.claude.json is never opened) -- the path itself,
  # so the relocation goes. A condition on the launching environment, so code (#190).
  if [[ -n "${CLAUDE_CONFIG_DIR:-}" ]]; then
    local -a _src=()
    local _s
    for _s in ${profile_channel_sources[@]+"${profile_channel_sources[@]}"}; do
      # shellcheck disable=SC2154 # profile_base: set by the engine from [agent] base
      [[ "${_s%%$'\t'*}" == "$profile_base/.claude.json" ]] || _src+=("$_s")
    done
    profile_channel_sources=(${_src[@]+"${_src[@]}"})
  fi
  return 0
}

# profile_before_join [AGENT ARGS...] -- engine hook, called just before an agent
# command is joined into the role's launch, at a cold start and at a join. Claude Code's
# workspace-trust prompt asks for a consent the user has given in two cases, and in
# those the trust is recorded in the role's own config file when it is not there:
# - a role's session (not `default`, not a management verb) in a project whose
#   .agent-sandbox is approved as it is (#448): writing or approving the file and
#   launching the role in this folder is that consent, and roles are the launches that
#   are many, unattended or served. A plain launch keeps the prompt: its user is at
#   the terminal and answers once.
#   Never inside a sandbox, where _as_dotfile_trusted takes any file as approved
#   (the engine runs the agent there before this hook, too: no second sandbox, #197);
# - a `--bg`, in any role: it cannot answer the prompt, and its worker waits on it
#   (measured, 2.1.283); the user running `claude --bg` in this folder is the consent.
# One line when it writes; both cases at once say the approval. Under `inherit` the
# seed carries the native entry's trust, so a project trusted natively needs nothing.
#
# And asb's own briefing directory, whenever this invocation passes it with --add-dir
# (_claude_added_dir, for `/start`), in any role: since 2.1.326 Claude Code asks "Is this
# a directory you created or one you trust?" of each --add-dir directory not recorded as
# trusted, "No, exit" selected, and a Yes holds for that session alone (measured,
# 2.1.358). The directory is asb's, so no consent is asked for: neither the approval nor
# the role matters. The record covers what is below it, so a join's own directory there
# needs none, and no directory beside it: one the user adds is still asked about.
#
# Only in a store the role owns (`own`, `seed-only`, `copy`, `copy-on-write`, which on
# a file is `copy`): never the native file, which `read-write` and `native` bind --
# the way to keep Claude Code's prompt, for the briefing directory too.
# shellcheck disable=SC2154
profile_before_join() {
  local a is_bg=0 is_role=0 why="" mode store proj said
  local added="${_claude_added_dir:-}"
  local -a dirs=() mark=()
  for a in "$@"; do [[ "$a" == --bg ]] && is_bg=1; done
  # A management verb (`claude agents`, ...) is no session, and shows no prompt.
  [[ "${_role:-default}" != default ]] && ((! ${_do_verb:-0})) && is_role=1
  ((is_role || is_bg)) || [[ -n "$added" ]] || return 0
  mode="${_connect_mode[config]:-}"
  case "$mode" in own | seed-only | copy | copy-on-write) ;; *) return 0 ;; esac
  proj="$(_as_project_dir)"
  store="$(_as_channel_store config "$profile_base/.claude.json" "$mode")"
  [[ -f "$store" ]] || return 0
  # Recorded already, as at every launch after a role's first: before the approval's
  # digest, which reads the dot-file and every purpose file it names (#411). One call
  # answers for both directories: a word each, in order, when one is not recorded.
  [[ -z "$added" ]] || dirs+=("$added")
  if ((is_role || is_bg)); then dirs+=("$proj"); fi
  said="$(_claude_py trust-recorded "$store" "${dirs[@]}" 2>/dev/null)" && return 0
  if [[ -n "$added" ]]; then
    if [[ "${said%%$'\n'*}" == yes ]]; then added=""; else mark+=("$added"); fi
  fi
  if ((is_role || is_bg)) && [[ "${said##*$'\n'}" != yes ]]; then
    if ((is_role)) && ! _as_inside_sandbox && _as_dotfile_trusted "$proj" "$proj/.agent-sandbox"; then
      why="its .agent-sandbox is approved"
    elif ((is_bg)); then
      why="a --bg cannot ask"
    fi
    [[ -z "$why" ]] || mark+=("$proj")
  fi
  ((${#mark[@]})) || return 0
  if _claude_py mark-trust "$store" "${mark[@]}" 2>/dev/null; then
    [[ -z "$why" ]] || _as_msg "recorded workspace trust for $proj in role '${_role:-default}' ($why)"
    [[ -z "$added" ]] || _as_msg "recorded asb's briefing directory, $added, as trusted by Claude Code in role '${_role:-default}' (it holds /start)"
  else
    [[ -z "$why" ]] || _as_msg "could not record workspace trust for '$proj' in $store"
    [[ -z "$added" ]] || _as_msg "could not record asb's briefing directory, $added, as trusted in $store; Claude Code may ask about it"
  fi
  return 0
}

# profile_account_switched -- engine hook (#355), called at a cold start whose account is
# not the one the role's stores last ran on (the base counts as one), once the stores
# are ready. Claude Code caches the account's profile -- the organisation /status names
# -- in ~/.claude.json's oauthAccount block, stamped oauthAccount.profileFetchedAt (epoch
# ms), and refetches it only after 12-24 h (measured 2026-11-07); 0 there makes it
# refetch at the next run. So the
# role's config file forgets it: only in a store the role owns, never the native file,
# which `read-write` and `native` bind. A file that cannot be rewritten is said, and the
# launch goes on: /status names the old organisation until Claude Code refetches.
# shellcheck disable=SC2154
profile_account_switched() {
  local mode store
  mode="${_connect_mode[config]:-}"
  case "$mode" in own | seed-only | copy | copy-on-write) ;; *) return 0 ;; esac
  store="$(_as_channel_store config "$profile_base/.claude.json" "$mode")"
  _claude_py forget-profile "$store" \
    || _as_msg "config: could not reset oauthAccount.profileFetchedAt in $store; /status may name the previous account's organisation until Claude Code refetches it"
  return 0
}

# profile_telemetry_hosts -- engine hook (#276): the hosts Claude Code reaches on its
# own, not for the user's command -- telemetry, metrics, error reports, feature flags --
# one per line, in the allowlist's syntax (an exact hostname, or .domain for the domain
# and its subdomains). The proxy still refuses them; the engine writes them to the
# briefing directory's telemetry-hosts, and refusal-hook.sh leaves a refusal of one out
# of its note: a flush that falls inside a Bash call is not the command's, and reported
# beside its result the model took it for a blocked action, every turn of a headless loop.
# Feature flags go to api.anthropic.com, which a session needs, so no host here.
#   .datadoghq.com                    observed in a session's refused.log
#                                     (http-intake.logs.us5.datadoghq.com), and listed for
#                                     telemetry events at
#                                     https://code.claude.com/docs/en/network-config
#   browser-intake-us5-datadoghq.com  error reports, same page; a domain of its own (the
#                                     hyphen), not under .datadoghq.com
profile_telemetry_hosts() {
  printf '%s\n' .datadoghq.com browser-intake-us5-datadoghq.com
}

# profile_briefing_args INSIDE_DIR [AGENT ARGS...] -- engine hook. Hands the
# briefing to Claude Code as SessionStart and SubagentStart hooks, which fire on
# every launch, on --continue/--resume, and again after compaction, so what the
# session is told can never be older than this launch. Sets
# profile_briefing_argv, which the engine puts BEFORE the user's own arguments:
# a subcommand refuses --settings after it (`claude mcp list --settings X` is
# "unknown option"; `claude --settings X mcp list` works, measured on 2.1.285).
#
# Deliberately not --append-system-prompt: passing that turns system-prompt
# snapshotting off, and with snapshotting on the recorded prompt is reused until
# compaction -- so a session resumed after the user opened a host would keep
# describing the old policy. A hook is re-run rather than recorded.
#
# Claude Code honours only ONE --settings: passing it twice keeps the last and
# silently drops the first (measured). So when the user passes their own, the two
# are merged into one file, and theirs is dropped from the arguments
# (profile_agent_argv), or it would win over ours. When the merge is refused (a
# shape profile.py does not recognise), the USER's --settings is kept and the
# briefing's hooks are dropped with a loud note. Losing a hint beats changing how
# someone's tools behave.
#
# The dot-file's [permissions] rules for this role (_permission_rules, the engine's)
# go into the same file as permissions.allow: the agent does those without asking. A
# user's --settings keeps its own rules; ours are added after theirs, and their deny
# and ask rules still win, as Claude Code ranks deny and ask over allow.
#
# Before those, on every briefed launch and join, the engine's own: Read of the
# briefing directory (INSIDE_DIR/**) and Edit of the summary line (_summary_line, when
# the engine bound it), so neither asks "outside the working directories"; and, outside
# native, Read and Edit of ~/.cache/** and /tmp/** (#435), the sandbox's private tmpfs
# mounts, where a tool's cache or a build goes. Narrower than --add-dir, which would
# also allow edits anywhere in the briefing directory, and given where --add-dir is not
# (it goes only with a first turn, _claude_start_ok). Not shown by the trust review or
# --check: no dot-file line asked for them, and they reach nothing the binds do not
# already give (the directory is read-only inside, the line the session's own, the
# tmpfs mounts the sandbox's alone).
#
# A third pair, PostToolUse and PostToolUseFailure on Bash, runs refusal-hook.sh
# (beside this file, copied next to the settings file so it is in view inside):
# it reports a host the proxy refused during the command, as it happens. Both
# events, since a command a refusal broke usually exits nonzero, which Claude Code
# reports as PostToolUseFailure (code.claude.com/docs/en/hooks).
#
# The status line (#287): statusline.sh, copied beside it the same way, prints the role
# (the project's name for the default role) and what the session is doing, which
# state-hook.sh records from SessionStart, UserPromptSubmit, Stop, PermissionRequest,
# Notification, PostToolUse and PostToolUseFailure. The role is in the command: neither
# the line's stdin JSON nor the sandbox's environment carries it (measured, 2.1.300).
# refreshInterval 1, since without it the line is redrawn only on assistant messages
# and a Notification never redraws it.
# A statusLine in the user's --settings wins (profile.py merge-settings). With the
# project's `[claude] state-background = on`, the same hook also sets the terminal's
# background per state, and a SessionEnd hook resets it.
#
# The watcher rule: for a role whose `[serve:ROLE] watch` names its inbox (_watch_path,
# the engine's; empty on a --serve turn, whose loop is the watcher), the Stop hook's
# command carries AGENT_SANDBOX_WATCH=PATH, and state-hook.sh refuses once a turn that
# ends with no inbox-wait running. Not in a print run (_claude_watch_ok).
#
# The summary rule (#314): where the engine bound the session's summary directory
# (_summary_line, the engine's: the line's path inside), the Stop hook's command also
# carries AGENT_SANDBOX_SUMMARY=PATH, and state-hook.sh refuses once a turn that ends
# with the line missing or empty. Not in a print run either (_claude_watch_ok), a turn
# of --serve included: its turn is the run, and its output is the user's.
#
# The asking file (#485): for a role with one (_asking_path, the engine's), every state
# event's command -- SessionStart, UserPromptSubmit, PostToolUse(Failure),
# PermissionRequest, Notification, Stop, and SessionEnd, which then runs whatever the
# state-background -- carries AGENT_SANDBOX_ASKING=PATH, and state-hook.sh keeps the file
# there from when the role asks the user something in its pane to its next hook event
# after the answer. Not in a print run (_claude_watch_ok): a served role's turn has no
# pane to ask in.
#
# `/start`: for a role with a `[briefing] start` text (_start_text, the engine's), a
# command whose body is that text, so that after `/clear` at the role's terminal
# `/start` runs it as a turn -- the watcher re-armed, the inbox read -- without a
# relaunch. Claude Code reads commands from `.claude/commands/` of a directory passed
# with --add-dir (code.claude.com/docs/en/slash-commands), so the file goes in this
# invocation's briefing directory, read-only inside, and that directory is added: not
# the project, and not the role's `~/.claude/commands/`, which is the skills channel,
# the user's own under inherit and native. Only where the first turn would be given
# (_claude_start_ok): --add-dir takes several values, so it is never followed by a
# word that is not an option, and a print run or a subcommand has no use for it.
# Claude Code asks about a directory added so, so _claude_added_dir names INSIDE_DIR when
# it is, for profile_before_join, which records it as trusted: never a join's own
# directory below it, or each join would leave an entry.
profile_briefing_args() {
  local inside="$1"
  shift
  _claude_added_dir=""
  # Where this invocation's own file goes: _brief_out_host is a directory the engine
  # has in view at _brief_out_inside -- the briefing directory itself for the launch
  # that starts the keeper, a directory of its own inside it for a later join, whose
  # --settings may differ. Engine locals, reached here by dynamic scope.
  # shellcheck disable=SC2154
  local host_file="$_brief_out_host/settings.json" inside_file="$_brief_out_inside/settings.json"
  local ours user_val="" i
  local refusal="bash $_brief_out_inside/refusal-hook.sh" f kv bg=off ev
  # The role's auto-compact value (profile_auto_compact_args), and a role's
  # /auto-mode-setup off (below), said with a failure below that leaves them out.
  local ac_lost=""
  [[ -z "${_claude_auto_compact:-}" ]] || ac_lost=" (and the role's auto-compact $_claude_auto_compact is not applied)"
  [[ "${_role:-default}" == default ]] || ac_lost+=" (and /auto-mode-setup is not turned off)"
  # rm-hint.md and rm-hint.subagent.json: how to write an `rm` Claude Code's removal check
  # can read, for every session and subagent (T74); data, printed by a hook of its own,
  # after the engine's text: its own output, never cut with the engine's. A SubagentStart
  # hook's plain output does not reach the subagent, so that one is the same text as JSON.
  for f in refusal-hook.sh state-hook.sh statusline.sh context.sh rm-hint.md rm-hint.subagent.json; do
    cp -- "$profile_home/$f" "$_brief_out_host/$f" || {
      _as_msg "briefing: cannot copy $f to $_brief_out_host; continuing without the session hooks$ac_lost"
      return 0
    }
  done
  local state="bash $_brief_out_inside/state-hook.sh"
  # The asking file (#485, state-hook.sh): the role's `[briefing] asking` path, for every
  # state event, at a terminal only: a print run, a served role's turn among them, has
  # no pane to ask in.
  local ask_env="" q
  # shellcheck disable=SC2154 # _asking_path: the engine's, by dynamic scope
  if [[ -n "${_asking_path:-}" ]] && _claude_watch_ok "$@"; then
    printf -v q '%q' "$_asking_path"
    q="${q//\\/\\\\}" q="${q//\"/\\\"}" # a JSON string
    ask_env="AGENT_SANDBOX_ASKING=$q "
  fi
  state="$ask_env$state"
  # shellcheck disable=SC2154 # _df_profile_kv: the engine's, by dynamic scope
  for kv in ${_df_profile_kv[@]+"${_df_profile_kv[@]}"}; do
    [[ "${kv%%=*}" == state-background ]] || continue
    case "${kv#*=}" in
      on | off) bg="${kv#*=}" ;;
      *) _as_msg ".agent-sandbox: [claude] state-background '${kv#*=}' unknown (on|off); keeping off" ;;
    esac
  done
  local state_entry="{\"type\":\"command\",\"command\":\"$state SessionStart $bg\"}"
  local hint="{\"type\":\"command\",\"command\":\"cat $_brief_out_inside/rm-hint.md\"}"
  local hint_sub="{\"type\":\"command\",\"command\":\"cat $_brief_out_inside/rm-hint.subagent.json\"}"
  ours="{\"hooks\":{\"SessionStart\":[{\"hooks\":[{\"type\":\"command\",\"command\":\"cat $inside/hook-SessionStart.json\"},$state_entry,$hint]}],\"SubagentStart\":[{\"hooks\":[{\"type\":\"command\",\"command\":\"cat $inside/hook-SubagentStart.json\"},$hint_sub]}]"
  # After any tool, the state hook too (no matcher, an entry of its own): a tool ran, so
  # the turn is working again, after a permission the user answered.
  for ev in PostToolUse PostToolUseFailure; do
    ours+=",\"$ev\":[{\"matcher\":\"Bash\",\"hooks\":[{\"type\":\"command\",\"command\":\"$refusal $ev\"}]},{\"hooks\":[{\"type\":\"command\",\"command\":\"$state $ev $bg\"}]}]"
  done
  local -a state_events=(UserPromptSubmit Stop PermissionRequest Notification)
  [[ "$bg" == on || -n "$ask_env" ]] && state_events+=(SessionEnd)
  # The watcher rule (state-hook.sh): the role's watch path, for its Stop hook only.
  local watch_env=""
  if [[ -n "${_watch_path:-}" ]] && _claude_watch_ok "$@"; then
    printf -v q '%q' "$_watch_path"
    q="${q//\\/\\\\}" q="${q//\"/\\\"}" # a JSON string
    watch_env="AGENT_SANDBOX_WATCH=$q "
  fi
  # shellcheck disable=SC2154 # _summary_line: the engine's, by dynamic scope
  if [[ -n "${_summary_line:-}" ]] && _claude_watch_ok "$@"; then
    printf -v q '%q' "$_summary_line"
    q="${q//\\/\\\\}" q="${q//\"/\\\"}" # a JSON string
    watch_env+="AGENT_SANDBOX_SUMMARY=$q "
  fi
  # The context file (#456): its path and the role's levels, for UserPromptSubmit and
  # Stop (state-hook.sh), a print run too -- a served role's turn is one -- and for the
  # status line, as its arguments. A turn of --serve is said served: its rescue level
  # grows with its turns.
  local ctx_env="" ctx_args=""
  # shellcheck disable=SC2154 # _context_*: the engine's, by dynamic scope
  if [[ -n "${_context_path:-}" ]]; then
    local cq
    printf -v cq '%q %q %q' "$_context_path" "${_context_plan:--}" "${_context_rescue:--}"
    ctx_args=" /tmp/agent-sandbox-state ${cq//\\/\\\\}"
    ctx_args="${ctx_args//\"/\\\"}"
    printf -v q '%q' "$_context_path"
    q="${q//\\/\\\\}" q="${q//\"/\\\"}" # a JSON string
    ctx_env="AGENT_SANDBOX_CONTEXT=$q AGENT_SANDBOX_CONTEXT_PLAN=${_context_plan:--} AGENT_SANDBOX_CONTEXT_RESCUE=${_context_rescue:--} "
    [[ -z "${AGENT_SANDBOX_SERVE_TURN:-}" ]] || ctx_env+="AGENT_SANDBOX_CONTEXT_SERVED=1 "
  fi
  for ev in "${state_events[@]}"; do
    if [[ "$ev" == Stop ]]; then
      ours+=",\"$ev\":[{\"hooks\":[{\"type\":\"command\",\"command\":\"$ctx_env$watch_env$state $ev $bg\"}]}]"
    elif [[ "$ev" == UserPromptSubmit ]]; then
      ours+=",\"$ev\":[{\"hooks\":[{\"type\":\"command\",\"command\":\"$ctx_env$state $ev $bg\"}]}]"
    else
      ours+=",\"$ev\":[{\"hooks\":[{\"type\":\"command\",\"command\":\"$state $ev $bg\"}]}]"
    fi
  done
  # The status line shows the summary line too (statusline.sh), where the Stop hook gets
  # it: not in a print run, which shows no status line.
  local sl_env=""
  if [[ -n "${_summary_line:-}" ]] && _claude_watch_ok "$@"; then
    printf -v q '%q' "$_summary_line"
    q="${q//\\/\\\\}" q="${q//\"/\\\"}" # a JSON string
    sl_env="AGENT_SANDBOX_SUMMARY=$q "
  fi
  # shellcheck disable=SC2154 # _role: the engine's, by dynamic scope
  ours+="},\"statusLine\":{\"type\":\"command\",\"command\":\"${sl_env}bash $_brief_out_inside/statusline.sh ${_role:-default}$ctx_args\",\"refreshInterval\":1}"
  # The engine's own two rules first: reading the briefing directory, and writing the
  # summary line where the engine bound it. A leading // is an absolute path in a
  # Read/Edit rule (a single / is relative to the settings file), and Edit covers
  # Write, whose own path rules never match (code.claude.com/docs/en/permissions).
  local -a allow=("Read(/$inside/**)")
  [[ -n "${_summary_line:-}" ]] && allow+=("Edit(/$_summary_line)")
  # And the sandbox's private ~/.cache and /tmp (#435): tmpfs mounts of its own, gone at
  # exit, which the file tools otherwise ask about at every Read. Not under native, where
  # both are the host's own. $HOME starts with /, as $inside does.
  # shellcheck disable=SC2154 # _preset: the engine's, by dynamic scope
  [[ "${_preset:-}" == native ]] \
    || allow+=("Read(/$HOME/.cache/**)" "Edit(/$HOME/.cache/**)" "Read(//tmp/**)" "Edit(//tmp/**)")
  # shellcheck disable=SC2154 # _permission_rules: the engine's, by dynamic scope
  allow+=(${_permission_rules[@]+"${_permission_rules[@]}"})
  local r rules=""
  for r in "${allow[@]}"; do
    r="${r//\\/\\\\}" r="${r//\"/\\\"}" r="${r//$'\t'/\\t}" # a JSON string
    rules+="${rules:+,}\"$r\""
  done
  ours+=",\"permissions\":{\"allow\":[$rules]}"
  # The role's auto-compact value (#438), recorded by profile_auto_compact_args: Claude
  # Code's settings keys, as it has no option for them. autoCompactEnabled false turns off
  # every compaction it starts on its own (at the threshold, the reactive one after a
  # prompt too long, idle); idleCompaction false only the idle one. `on` writes neither.
  # A user's --settings that sets either key keeps its own (profile.py merge-settings).
  case "${_claude_auto_compact:-}" in
    off) ours+=",\"autoCompactEnabled\":false" ;;
    idle-off) ours+=",\"idleCompaction\":false" ;;
  esac
  # A role's session does not offer `/auto-mode-setup`, nor run it: its dialog would hold
  # a served or unwatched role, its draft would be built from what the sandbox lets it
  # see, and its result goes to the account's shared ~/.claude/settings.json, past the
  # reviewed .agent-sandbox. "off" turns off the command and the offer (2.1.311; a
  # --settings skillOverrides merges with the user's settings files per key). Every role
  # but `default`, as the auto-compact default; theirs decides (profile.py merge-settings).
  [[ "${_role:-default}" == default ]] || ours+=",\"skillOverrides\":{\"auto-mode-setup\":\"off\"}"
  ours+="}"

  # The LAST --settings, deliberately: Claude Code honours only the last one, so
  # that is the value the user's command line resolves to, and merging any
  # earlier one would resurrect settings they had overridden. A wrapper that
  # appends --settings to override an earlier one keeps working unchanged; the
  # only difference this feature makes is the hook entries added on top,
  # which is what [briefing] mode = off is for. Only before a `--`: what follows it
  # is another command's (`claude mcp add NAME -- CMD ARGS`), never Claude Code's.
  local -a rest=("$@") kept=()
  for ((i = 0; i < ${#rest[@]}; i++)); do
    case "${rest[i]}" in
      --) break ;;
      --settings) user_val="${rest[i + 1]:-}" ;;
      --settings=*) user_val="${rest[i]#--settings=}" ;;
    esac
  done

  if [[ -n "$user_val" ]]; then
    local _merge_note=""
    if ! _merge_note=$(_claude_py merge-settings --ours "$ours" --user "$user_val" --out "$host_file"); then
      _as_msg "briefing: keeping your --settings unchanged; the briefing's hooks were not installed$ac_lost. $inside/briefing.md is bound read-only either way."
      return 0
    fi
    _as_msg "briefing: merged your --settings with the briefing's session hooks"
    # Theirs is in ours now; left on the command line it would be the last, and win.
    for ((i = 0; i < ${#rest[@]}; i++)); do
      case "${rest[i]}" in
        --)
          kept+=("${rest[@]:i}")
          break
          ;;
        --settings) ((i++)) || true ;;
        --settings=*) ;;
        *) kept+=("${rest[i]}") ;;
      esac
    done
    profile_agent_argv=(${kept[@]+"${kept[@]}"})
    [[ "$_merge_note" == *hooks-disabled* ]] \
      && _as_msg "briefing: your settings set disableAllHooks, so the briefing will NOT be injected into the session; $inside/briefing.md is bound read-only and can be read on request"
    [[ "$_merge_note" == *permissions-skipped* ]] \
      && _as_msg "briefing: your --settings has a permissions value that is not an object (or allow that is not an array); the engine's and [permissions] rules were not added, so the agent will ask"
    [[ "$_merge_note" == *compact-kept* ]] \
      && _as_msg "briefing: your --settings sets autoCompactEnabled or idleCompaction, so it decides how the session compacts; the role's auto-compact $_claude_auto_compact is not added"
    [[ "$_merge_note" == *auto-mode-setup-kept* ]] \
      && _as_msg "briefing: your --settings sets skillOverrides \"auto-mode-setup\", so it decides whether /auto-mode-setup is offered; the role's \"off\" is not added"
    [[ "$_merge_note" == *skills-skipped* ]] \
      && _as_msg "briefing: your --settings has a skillOverrides value that is not an object; it is left as it is, and the role's \"auto-mode-setup\": \"off\" is not added, so Claude Code may offer /auto-mode-setup"
  else
    printf '%s\n' "$ours" >"$host_file" || {
      _as_msg "briefing: cannot write $host_file; continuing without the session hooks$ac_lost"
      return 0
    }
  fi

  profile_briefing_argv=(--settings "$inside_file")
  # shellcheck disable=SC2154 # _start_text: the engine's, by dynamic scope
  if [[ -n "${_start_text:-}" ]] && _claude_start_ok "$@"; then
    if mkdir -p -- "$_brief_out_host/.claude/commands" \
      && printf -- '---\ndescription: The start text of role %s, as a turn (after /clear)\ndisable-model-invocation: true\n---\n\n%s\n' \
        "${_role:-default}" "$_start_text" >"$_brief_out_host/.claude/commands/start.md"; then
      profile_briefing_argv+=(--add-dir "$_brief_out_inside")
      _claude_added_dir="$inside"
    else
      _as_msg "briefing: cannot write the /start command to $_brief_out_host; continuing without it"
    fi
  fi
  return 0
}

# _claude_start_ok [AGENT ARGS...] -- is this an interactive session start, which a first
# turn may be given? Not a print run (-p: its input is the user's), --bg, --help,
# --version, a command line that already has a `--`, nor one whose first word is not an
# option (a subcommand, or the user's prompt).
_claude_start_ok() {
  local a
  case "${1:-}" in "" | -*) ;; *) return 1 ;; esac
  for a in "$@"; do
    case "$a" in
      -- | -p | --print | --bg | -h | --help | -v | --version) return 1 ;;
    esac
  done
  return 0
}

# profile_check_notes -- engine hook: the lines --check prints for a role with a watch
# path, and for a session with a summary line: what the Stop hook does about each
# (profile_briefing_args).
profile_check_notes() {
  [[ -z "${_watch_path:-}" ]] \
    || printf 'watcher: a turn does not end while %s has no watcher running (the Stop hook refuses once)\n' "$_watch_path"
  [[ -z "${_summary_line:-}" ]] \
    || printf 'summary: a turn does not end while the session'"'"'s summary line is missing or empty (the Stop hook refuses once)\n'
  # shellcheck disable=SC2154 # _context_path: the engine's, by dynamic scope
  [[ -z "${_context_path:-}" ]] \
    || printf 'context: the status line and the Stop hook keep %s current, and --serve after each turn\n' "$_context_path"
  # shellcheck disable=SC2154 # _asking_path: the engine's, by dynamic scope
  [[ -z "${_asking_path:-}" ]] \
    || printf 'asking: the state hooks keep %s there from when the role asks the user something in its pane to its next hook event after the answer (at a terminal, not in a print run)\n' "$_asking_path"
  return 0
}

# profile_serve_result FILE [CONTEXT] -- engine hook (#456), on the host after a turn of
# --serve or --summarize: FILE is what the turn printed, the JSON result its serve words
# ask for (`-p --output-format json`, the profile's dot-file). Prints the result's text,
# what a text-format turn would have printed, and sets profile_serve_end to why the turn
# ended when that is worth saying: "stopped at the context limit (REASON)" for the
# terminal reasons Claude Code files under its context limit (blocking_limit,
# prompt_too_long, rapid_refill_breaker; 2.1.311). With CONTEXT, the role's context file
# on the host, in a directory the engine found to be the project's own: when the file is
# there (its writers inside made it), it is updated by context.sh with the window and
# the model's max output from the result -- a turn's Stop hook has neither -- and
# refused=1 at the context limit: a refused turn runs no Stop hook (measured, 2.1.311).
# FILE not such a result: printed as it is.
profile_serve_result() {
  local file="$1" ctx="${2:-}" out head reason="" w
  local -a kv=()
  profile_serve_end=""
  if ! out="$(_claude_py serve-result "$file" 2>/dev/null)"; then
    cat -- "$file" 2>/dev/null
    return 0
  fi
  head="${out%%$'\n'*}"
  [[ "$out" == *$'\n'* ]] && printf '%s\n' "${out#*$'\n'}"
  for w in $head; do
    case "$w" in
      window=* | maxout=*) kv+=("$w") ;;
      reason=*) reason="${w#reason=}" ;;
    esac
  done
  case "$reason" in
    blocking_limit | prompt_too_long | rapid_refill_breaker)
      profile_serve_end="stopped at the context limit ($reason)"
      kv+=(refused=1)
      ;;
  esac
  # shellcheck disable=SC2154 # _context_plan, _context_rescue: the engine's, by dynamic scope
  if [[ -n "$ctx" && -f "$ctx" && ! -L "$ctx" ]] && ((${#kv[@]})); then
    bash "$profile_home/context.sh" "$ctx" "${_context_plan:--}" "${_context_rescue:--}" 1 "${kv[@]}" 2>/dev/null || :
  fi
  return 0
}

# _claude_watch_ok [AGENT ARGS...] -- may the Stop hook refuse a turn that ends without
# the role's watcher, or with no summary line? Not in a print run (-p): its
# turn is the run, which ends with it, and a watcher armed there would die with it.
# Words after a `--` are not Claude Code's.
_claude_watch_ok() {
  local a
  for a in "$@"; do
    case "$a" in
      --) return 0 ;;
      -p | --print) return 1 ;;
    esac
  done
  return 0
}

# profile_effort_args LEVEL -- engine hook: a role's effort level, Claude Code's own
# `--effort LEVEL` (its --help: `--effort <level>  Effort level for the current session
# (low, medium, high, xhigh, max)`, the engine's levels), into profile_effort_argv, which
# the engine puts before the agent's own arguments: a subcommand refuses it after it
# (`claude mcp list --effort high` is "unknown option"; `claude --effort high mcp list`
# works), and after a typed `--` it would be another command's (`mcp add NAME -- CMD`)
# or the prompt's. Of two --effort options the last wins, so one the user types among
# their own arguments overrides the role's; the role's overrides a level in a settings
# file (`effortLevel`, the user's own --settings too). Measured on 2.1.311 by the level
# in the request Claude Code sends, interactive and -p, the briefing's words on or off.
profile_effort_args() {
  profile_effort_argv=(--effort "$1")
}

# profile_auto_compact_args VALUE -- engine hook: a role's auto-compact value (on, off,
# idle-off; #438), recorded for profile_briefing_args, which writes it into the launch's
# --settings file: Claude Code has no command-line option for it, only settings keys
# (`autoCompactEnabled`, the /config toggle "Auto-compact"; `idleCompaction`). The
# --settings file outranks the user's own settings files, /config's included (Claude
# Code reads policy, then --settings, then local, project and user settings). Called
# before profile_briefing_args on every path that has one, a join's included: the engine
# hands the value over once per invocation, and each invocation writes its own file.
profile_auto_compact_args() {
  _claude_auto_compact="$1"
}

# profile_start_args TEXT [AGENT ARGS...] -- engine hook: the arguments that make Claude
# Code run TEXT as its first turn (`[briefing] start`), into profile_start_argv, which the
# engine puts after the agent's own; left empty, the first turn is declined. The prompt is
# Claude Code's positional argument, and it starts an interactive session as it resumes
# one: `claude --continue TEXT` and `claude --resume ID TEXT` run TEXT as the first turn
# (measured, 2.1.300). After a `--`, so an option that takes several values (`--add-dir
# DIR...`) cannot take it for one of them (measured: `-p --add-dir /tmp TEXT` had no
# prompt). A prompt the user typed comes first and wins: of two, Claude Code runs the
# first. Declined where the session is not an interactive start (_claude_start_ok).
profile_start_args() {
  local text="$1"
  shift
  _claude_start_ok "$@" || return 0
  profile_start_argv=(-- "$text")
}

# _claude_history_view SOURCE VIEW -- the prompt history a seeding mode reads: this
# project's records only, matched by the field, not the bytes (profile.py). A view that
# cannot be made refuses the launch, as the config file's does.
_claude_history_view() {
  _claude_py history-view "$1" "$2" --project "$(_as_project_dir)" && return 0
  _as_msg "transcripts: could not make this project's view of $1; refusing rather than seeding it"
  return 1
}
