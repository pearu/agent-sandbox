#!/usr/bin/env bash
# contract-dump.sh ENGINE contract DIR...  -- what the engine has of each profile DIR's
#                                             agent-sandbox and versions, as it plays the answer
# contract-dump.sh ENGINE facts DIR...     -- and the lines of its facts, as the review asks
# contract-dump.sh ENGINE agent CASES      -- and of a role's agent, for each case
# contract-dump.sh ENGINE values WORD...   -- which WORDs it takes for a host, and its lists of
#                                             the names a step may have
# for tests/python/test_contract.py and test_agent.py (#504, Stage 4b; gone with the bridge, at
# Stage 5a). On stdout, NUL-ended: a case's name, then NAME COUNT VALUE... of each variable that
# is set and of `said` (a notice with a `!` before it), then an empty name.
# CASES, NUL-ended: FILE ROLE SEVERAL COUNT FORM... of each, a FORM `--agent=X` or `--account=X`;
# SEVERAL 1: ROLE is one of --roles', whose pane takes the forms that are its own.
# T103_BASE, a variable a file may name (base-env), is DIR/moved's text, where that is there.
# shellcheck disable=SC2034,SC2154 # the contract's variables and the resolvers': by dynamic scope
set -uo pipefail
# shellcheck source=/dev/null
source "$1"
engine="$1" profile_dir=/none invoked=asb
what="$2"
shift 2

_as_msg() { said+=("$1"); }
_as_msg_warning() { said+=("!$1"); }
_as_path_protected() { [[ "$1" == "$HOME"/.ssh ]]; } # connect's own rule, short
_as_project_dir() { printf /proj; }
profile_slug() { printf 'S%s' "${1//[^a-z0-9]/-}"; }

put() { (($# == 1)) || printf '%s\0' "$1" "$(($# - 1))" "${@:2}"; }

ARRAYS=(profile_verbs profile_verbs_observe profile_daemon_argv profile_status_argv profile_serve_new profile_serve_resume
  profile_resume profile_account_paths profile_login profile_account_expiry profile_install profile_hide profile_visible
  profile_env_pass profile_env_set profile_env_refuse _profile_allow_hosts profile_channels profile_channel_sources
  profile_channel_filters profile_channel_vendor profile_channel_start profile_channel_links profile_channel_presets
  profile_channel_templates profile_channel_reach profile_channel_env profile_channel_create profile_channel_login profile_versions
  profile_dotfile_keys)
SCALARS=(profile_command profile_clear profile_login_set profile_login_renew profile_base profile_base_env profile_base_from
  profile_version_pin profile_self_contained profile_project_env_set profile_by_name_only)

contract() { # DIR
  local profile="${1##*/}" profile_home="$1" v rc
  local -a "${ARRAYS[@]}" said=()
  local "${SCALARS[@]}"
  # as a profile's script could leave each: what the file adds to, and what it replaces
  for v in "${ARRAYS[@]}"; do eval "$v=()"; done
  for v in "${SCALARS[@]}"; do printf -v "$v" %s ""; done
  profile_verbs=(script) profile_login=(script) profile_account_expiry=(script x) profile_install=(script) profile_command=script
  profile_clear=script profile_login_renew=script profile_env_set=(SCRIPT=1) profile_channels=(script)
  unset T103_BASE
  [[ ! -e "$1/moved" ]] || { mapfile -d '' v <"$1/moved" && export T103_BASE="${v[0]-}"; }
  printf '%s\0' "$1"
  _as_profile_dotfile "$1/agent-sandbox"
  put status $?
  _as_profile_versions "$1/versions"
  for v in "${ARRAYS[@]}"; do
    local -n arr="$v"
    put "$v" ${arr[@]+"${arr[@]}"}
  done
  for v in "${SCALARS[@]}"; do [[ -z "${!v}" ]] || put "$v" "${!v}"; done
  put said ${said[@]+"${said[@]}"}
  printf '\0'
}

facts() { # DIR
  local -a lines=()
  unset T103_BASE
  [[ ! -e "$1/moved" ]] || { mapfile -d '' v <"$1/moved" && export T103_BASE="${v[0]-}"; }
  mapfile -d '' -t lines < <(_as_profile_facts "$1/profile.sh" channels)
  printf '%s\0' "$1"
  put facts "${lines[@]}"
  printf '\0'
}

agent() { # FILE ROLE SEVERAL FORM...
  local role="$2" e v
  local -a said=() _agent_cmd=() _df_asked=("role=$2")
  local _agent_cmd_from="" _acct_name="" _acct_from="" _effort="" _effort_from="" _auto_compact="" _auto_compact_from=""
  local _context_plan="" _context_plan_from="" _context_rescue="" _context_rescue_from="" _dp_place="" _dp_role=""
  local -A _ra=()
  printf '%s\0' "${1##*/} $role $3 ${*:4}"
  ((! $3)) || _df_asked+=(whose=roles) # one of --roles'
  for e in "${@:4}"; do _df_asked+=("${e#--}"); done
  _as_df_texts=() _as_df_places=() _as_df_steps=() # each case an invocation of its own
  _as_dotfile_place "$1"
  _as_agent_resolve "$role" "$_dp_place"
  put agent-status $?
  put agent ${_agent_cmd[@]+"${_agent_cmd[@]}"}
  put agent-from ${_agent_cmd_from:+"$_agent_cmd_from"}
  put agent-said ${said[@]+"${said[@]}"}
  said=()
  _as_account_resolve "$role" "$_dp_place"
  put account-status $?
  put account ${_acct_name:+"$_acct_name"}
  put account-from ${_acct_from:+"$_acct_from"}
  put account-said ${said[@]+"${said[@]}"}
  _as_effort_resolve "$role" "$_dp_place"
  _as_auto_compact_resolve "$role" "$_dp_place"
  _as_context_levels_resolve "$role" "$_dp_place"
  _as_role_agent "$role" "$_dp_place"
  for v in _effort _auto_compact _context_plan _context_rescue; do
    e="${v}_from"
    put "$v" "${!v}" "${!e}"
  done
  put accounts "${_ra[accounts]-}" "${_ra[accounts_from]-}"
  printf '\0'
}

case "$what" in
  contract)
    # each asked for as it is read: the variable it may name is its own
    for d; do contract "$d"; done
    ;;
  facts) for d; do facts "$d"; done ;;
  agent)
    mapfile -d '' -t w <"$1"
    for ((i = 0; i < ${#w[@]}; i += 4 + w[i + 3])); do agent "${w[@]:i:3}" "${w[@]:i+4:w[i + 3]}"; done
    ;;
  values)
    printf '%s\0' host
    for w; do if [[ "$w" =~ $_as_hostre ]]; then put "$w" 1; else put "$w" 0; fi; done
    printf '\0%s\0' names
    read -r -a names <<<"$_as_contract_names"
    put contract "${names[@]}"
    read -r -a names <<<"$_as_ra_names"
    put agent "${names[@]}"
    printf '\0'
    ;;
esac
