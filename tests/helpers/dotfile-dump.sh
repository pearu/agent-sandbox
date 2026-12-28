#!/usr/bin/env bash
# dotfile-dump.sh ENGINE CASES -- what the engine has of a .agent-sandbox as it plays an answer
# (_as_line_play), for tests/python/test_policy.py (#504, Stage 4a; gone with the names, at Stage 5a).
# CASES, NUL-ended: FILE, a name; ROLE; and the answer, as cli.encoded writes it, for a launch of claude as ROLE.
# On stdout, NUL-ended: of each case, FILE ROLE, then NAME COUNT VALUE... of each
# variable that is set, and of `one:SECTION.KEY` (what the engine's
# readers pick for ROLE), then an empty name. An array that bash keeps with each line's glob
# until it is read is given here as that reader reads it, by [[ ROLE == GLOB ]]: GLOBBED.
# shellcheck disable=SC2034,SC2154 # the _df_* and the pickers' variables: the engine's, by dynamic scope
set -uo pipefail
# shellcheck source=/dev/null
source "$1"

ARRAYS=(_df_share _df_env_set _df_profile_kv)
GLOBBED=(_df_connect _df_preset_by _df_role_globs _df_briefing_globs _df_briefing_files _df_briefing_start
  _df_briefing_context _df_briefing_asking _df_serve _df_agent)
SCALARS=(_df_share_set _df_overlay_mode)

put() { (($# == 1)) || printf '%s\0' "$1" "$(($# - 1))" "${@:2}"; }

picks() { # ROLE -- by the engine's own readers of the lines kept with a glob
  local role="$1" k _start_as _context_as _asking_as _serve_watch _serve_prompt e
  _as_briefing_start_resolve "$role"
  put one:briefing.start ${_start_as:+"$_start_as"}
  _as_briefing_context_resolve "$role"
  put one:briefing.context ${_context_as:+"$_context_as"}
  _as_briefing_asking_resolve "$role"
  put one:briefing.asking ${_asking_as:+"$_asking_as"}
  _as_serve_resolve "$role"
  put one:serve.watch ${_serve_watch:+"$_serve_watch"}
  put one:serve.prompt ${_serve_prompt:+"$_serve_prompt"}
  # the two that are read in place: the launch's loop, the purpose file's
  k=""
  for e in ${_df_preset_by[@]+"${_df_preset_by[@]}"}; do
    # shellcheck disable=SC2053 # the glob is the pattern
    [[ "$role" == ${e%%$'\t'*} ]] && k="${e#*$'\t'}"
  done
  put one:sandbox.preset ${k:+"$k"}
  k=""
  for e in ${_df_briefing_files[@]+"${_df_briefing_files[@]}"}; do
    # shellcheck disable=SC2053 # the glob is the pattern
    [[ "$role" == ${e%%$'\t'*} ]] && k="${e#*$'\t'}"
  done
  put one:briefing.file ${k:+"$k"}
}

dump() { # FILE ROLE ANSWER
  local -a "${ARRAYS[@]}" "${GLOBBED[@]}" got=() _contract=() kept
  local "${SCALARS[@]}" _df_preset="" profile=claude _line_own="" _line_open="" v e i role="$2" ans="$3"
  for v in "${ARRAYS[@]}" "${GLOBBED[@]}"; do eval "$v=()"; done
  for v in "${SCALARS[@]}"; do printf -v "$v" %s ""; done
  _df_share_set=0
  _as_line_play || return 1
  printf '%s\0' "$1" "$2"
  for v in "${ARRAYS[@]}"; do
    local -n arr="$v"
    put "$v" ${arr[@]+"${arr[@]}"}
  done
  for v in "${GLOBBED[@]}"; do
    local -n arr="$v"
    kept=()
    for e in ${arr[@]+"${arr[@]}"}; do
      # shellcheck disable=SC2053 # the glob is the pattern
      [[ "$role" == ${e%%$'\t'*} ]] && kept+=("$e")
    done
    put "$v" ${kept[@]+"${kept[@]}"}
  done
  for v in "${SCALARS[@]}"; do [[ -z "${!v}" ]] || put "$v" "${!v}"; done
  picks "$role"
  printf '\0'
}

mapfile -d '' -t w <"$2"
for ((c = 0; c < ${#w[@]}; c += 3)); do dump "${w[@]:c:3}" || exit 1; done
