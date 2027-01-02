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
# account's (`[agent] account-paths`: with an account named, the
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
# Its dot-file's to say, and refused at a launch when the script sets them: the agent's
# command, that every launch has a proxy of its own, that a project's [env] NAME = VALUE is
# set, that the profile is chosen by --profile alone, and which keys a project's section
# may have ([agent] command, self-contained, project-env-set, by-name-only, project-keys;
# docs/profiles.md).
#
# Functions a profile defines:
#
#   profile_serve_result FILE [CONTEXT]
#                               optional (#456). On the host, after a turn of
#                               --serve (and a failed --summarize turn): prints
#                               the turn's output from FILE, sets
#                               profile_serve_end to why it ended when that is
#                               worth saying, and may update the role's context
#                               file CONTEXT, given when its directory is the
#                               project's own. Without it, FILE is printed.
#
# What the engine provides to a profile: profile_bin (the agent executable,
# resolved), AGENT_SANDBOX_ENGINE (real path of the engine file),
# AGENT_SANDBOX_PROFILE (this profile's name),
# AGENT_SANDBOX_PROFILE_DIR, _as_msg (prefixed stderr messages), and, by
# dynamic scope in profile_serve_result, _context_plan and _context_rescue: the levels of
# the role's context file (#456, a percent without its %, tokens; `-` for never). What a
# session is started with is the module's, profile.py beside this file (session()). A
# profile must not touch the engine's bwrap argument list directly -- the
# declarations above are the whole interface, so that the sandbox's isolation
# guarantees stay reviewable in one place (the engine).

# The profile_* variables below are the contract: the engine reads them after sourcing
# this file, so shellcheck sees them as unused here. Before the first command, so for the
# whole file.
# shellcheck disable=SC2034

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

# ~/.claude.json is NOT created when absent. Measured on 2.1.286: with none, Claude Code
# runs and writes its own; with a 0-byte one it reports the file "corrupted", backs it
# up and fails -- which is what creating one here did under `native` and `config =
# read-write`, where it is the file Claude Code reads. The seeding modes need nothing
# there: the filter seeds {"projects": {}} from a missing file, and `own` starts from
# config.json: {"hasCompletedOnboarding": true}, since on an empty file Claude Code 2.1.285
# runs its first-run onboarding, whose login step asks for a login beside valid
# credentials (measured 2026-10-12; 2.1.296 does not).

# ----- the config file: the `config` channel ----------------------------------
# ~/.claude.json is app state -- onboarding, tips, caches -- plus three things that
# are per project or user-authored: the per-project entries (folder trust, allowed
# tools, MCP servers added for that project, the last opening prompt), the user-level
# mcpServers, and the account. Bound whole it was two channels at once (leak study
# rows 10 and 11): a sandboxed session read every other project's entry, and what it
# wrote reached every other session. It is now the `config` channel, whose source is
# ~/.claude.json, or $CLAUDE_CONFIG_DIR/.claude.json where that is set: with it, ~/.claude.json
# is never opened (measured). This is the profile's half of it.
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
