#!/usr/bin/env bash
# dotfile-dump.sh ENGINE VIEWS FILE... -- what the engine has of each FILE as it plays the
# bridge's answer, for tests/python/test_policy.py (#504, Stage 4a; gone with the bridge, at
# Stage 5a). VIEWS, blank-separated:
#   own       a profile's own file (_as_profile_dotfile's parse, where [agent] is the profile's),
#             every role's lines with it
#   review    every role's lines, [claude] and [sshd] being profiles' (_as_trust_notes')
#   =ROLE     a launch of claude as ROLE: the parse, then _as_dotfile_apply_role ROLE
# On stdout, NUL-ended: for each file and view, FILE VIEW, then NAME COUNT VALUE... of each
# variable that is set, of `said` (the warnings) and of `one:SECTION.KEY` (what the engine's
# readers pick for ROLE), then an empty name. An array that bash keeps with each line's glob
# until it is read is given here as that reader reads it, by [[ ROLE == GLOB ]]: GLOBBED.
# shellcheck disable=SC2034,SC2154 # the _df_* and the pickers' variables: the engine's, by dynamic scope
set -uo pipefail
# shellcheck source=/dev/null
source "$1"
engine="$1" profile_dir="${1%/*}/profiles" views="$2"
shift 2

ARRAYS=(_df_allow _df_deny _df_share _df_forward _df_env_set _df_env_set_by _df_env_refuse _df_channel_lines
  _df_preset_lines _df_net_host_port _df_net_agent_port _df_ssh _df_perm _df_gpu_devices _df_remote
  _df_profile_kv _df_profile_pairs _df_profile_vals _df_role_lines)
GLOBBED=(_df_connect _df_preset_by _df_role_globs _df_briefing_globs _df_briefing_files _df_briefing_start
  _df_briefing_context _df_briefing_asking _df_serve _df_agent)
SCALARS=(_df_net_git _df_net_retrieve_only _df_net_hosts _df_hosts_seen _df_net_mode _df_share_set _df_conda_name
  _df_conda_prefix _df_conda_write _df_conda_pkgs _df_conda_base _df_gpu_mode _df_seccomp_mode _df_briefing_mode
  _df_overlay_mode _df_role)
AGENT=(command account accounts effort auto-compact context-plan context-rescue)

_as_msg_warning() { said+=("$1"); }

put() { (($# == 1)) || printf '%s\0' "$1" "$(($# - 1))" "${@:2}"; }

picks() { # ROLE -- by the engine's own readers of the lines kept with a glob
  local role="$1" k _dp_val _dp_from _start_as _context_as _asking_as _serve_watch _serve_prompt e
  for k in "${AGENT[@]}"; do
    _as_dotfile_pick "$role" "$k" ${_df_agent[@]+"${_df_agent[@]}"}
    put "one:agent.$k" ${_dp_val:+"$_dp_val"}
  done
  _as_briefing_start_resolve "$role"
  put one:briefing.start ${_start_as:+"$_start_as"}
  _as_briefing_context_resolve "$role"
  put one:briefing.context ${_context_as:+"$_context_as"}
  _as_briefing_asking_resolve "$role"
  put one:briefing.asking ${_asking_as:+"$_asking_as"}
  _as_serve_resolve "$role"
  put one:serve.watch ${_serve_watch:+"$_serve_watch"}
  put one:serve.prompt ${_serve_prompt:+"$_serve_prompt"}
  # the three that are read in place: the launch's loop, the purpose file's, the devices' last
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
  if ((${#_df_gpu_devices[@]})); then
    e="${_df_gpu_devices[${#_df_gpu_devices[@]} - 1]}"
    e="${e#*$'\t'}"
    put one:gpu.devices ${e:+"$e"}
  fi
}

dump() { # FILE VIEW
  local -a "${ARRAYS[@]}" "${GLOBBED[@]}" _df_profile_names=() said=() kept
  local "${SCALARS[@]}" _df_preset="" profile="" v e role="${2#=}"
  for v in "${ARRAYS[@]}" "${GLOBBED[@]}"; do eval "$v=()"; done
  for v in "${SCALARS[@]}"; do printf -v "$v" %s ""; done
  _df_share_set=0
  case "$2" in
    own) profile=agent ;;
    review) _df_profile_names=(claude sshd) ;;
    =*) profile=claude ;;
  esac
  _as_dotfile_parse "$1"
  case "$2" in
    own | review) _as_dotfile_apply_role --all ;;
    =*) _as_dotfile_apply_role "$role" ;;
  esac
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
      [[ "$2" != =* || "$role" == ${e%%$'\t'*} ]] && kept+=("$e")
    done
    put "$v" ${kept[@]+"${kept[@]}"}
  done
  for v in "${SCALARS[@]}"; do [[ -z "${!v}" ]] || put "$v" "${!v}"; done
  put said ${said[@]+"${said[@]}"}
  [[ "$2" != =* ]] || picks "$role"
  printf '\0'
}

# every file in one start for each kind it is read as, as a launch asks for its own
ask=()
for f; do
  [[ " $views " != *" own "* ]] || ask+=(agent "$f")
  [[ "$views" == own ]] || ask+=("" "$f")
done
_as_dotfile_ask "${ask[@]}" || exit 1

for f; do
  for v in $views; do dump "$f" "$v"; done
done
