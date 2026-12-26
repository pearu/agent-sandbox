#!/usr/bin/env bash
# contract-dump.sh ENGINE contract DIR...  -- what the engine has of each profile DIR's
#                                             agent-sandbox and versions, as it plays the answer
# contract-dump.sh ENGINE agent CASES      -- and of a role's agent, for each case
# contract-dump.sh ENGINE values WORD...   -- and which WORDs it takes for each kind of value
# for tests/python/test_contract.py and test_agent.py (#504, Stage 4b; the first gone with the
# bridge, at Stage 5a, the others with those resolvers). On stdout, NUL-ended: a case's name, then NAME COUNT VALUE... of each variable that is
# set and of `said` (a notice with a `!` before it), then an empty name.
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
  profile_channel_templates profile_channel_reach profile_channel_env profile_channel_create profile_channel_login profile_versions)
SCALARS=(profile_command profile_clear profile_login_set profile_login_renew profile_base profile_base_env profile_base_from
  profile_version_pin)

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

agent() { # FILE ROLE SEVERAL FORM...
  local role="$2" several="$3" e rc v
  local -a lines=() said=() _agent_flag=() _account_flag=() _agent_cmd=()
  local _agent_cmd_from="" _acct_name="" _acct_from="" _effort="" _effort_from="" _auto_compact="" _auto_compact_from=""
  local _context_plan="" _context_plan_from="" _context_rescue="" _context_rescue_from="" _dp_val="" _dp_from=""
  local _af_role _af_agent _af_acct
  printf '%s\0' "${1##*/} $role $several ${*:4}"
  mapfile -t lines < <(_as_dotfile_agent "$1")
  lines=(${lines[@]+"${lines[@]:1}"})
  for e in "${@:4}"; do
    _af_role=""
    if ((several)); then # as _as_roles_open leaves a pane its own
      if [[ "$e" == --agent=* ]]; then _as_agent_flag_split "${e#*=}"; else _as_account_flag_split "${e#*=}"; fi || :
      said=()
      # shellcheck disable=SC2053 # the glob is the pattern
      [[ -z "$_af_role" || "$role" == $_af_role ]] || continue
    fi
    if [[ "$e" == --agent=* ]]; then _agent_flag+=("${e#*=}"); else _account_flag+=("${e#*=}"); fi
  done
  _as_agent_resolve "$role" ${lines[@]+"${lines[@]}"}
  put agent-status $?
  put agent ${_agent_cmd[@]+"${_agent_cmd[@]}"}
  put agent-from ${_agent_cmd_from:+"$_agent_cmd_from"}
  put agent-said ${said[@]+"${said[@]}"}
  said=()
  _as_account_resolve "$role" ${lines[@]+"${lines[@]}"}
  put account-status $?
  put account ${_acct_name:+"$_acct_name"}
  put account-from ${_acct_from:+"$_acct_from"}
  put account-said ${said[@]+"${said[@]}"}
  _as_effort_resolve "$role" ${lines[@]+"${lines[@]}"}
  _as_auto_compact_resolve "$role" ${lines[@]+"${lines[@]}"}
  _as_context_levels_resolve "$role" ${lines[@]+"${lines[@]}"}
  _as_dotfile_pick "$role" accounts ${lines[@]+"${lines[@]}"}
  for v in _effort _auto_compact _context_plan _context_rescue; do
    e="${v}_from"
    put "$v" "${!v}" "${!e}"
  done
  put accounts "$_dp_val" "$_dp_from"
  printf '\0'
}

case "$what" in
  contract)
    # each asked for as it is read: the variable it may name is its own
    for d; do contract "$d"; done
    ;;
  agent)
    mapfile -d '' -t w <"$1"
    ask=()
    for ((i = 0; i < ${#w[@]}; i += 4 + w[i + 3])); do ask+=("" "${w[i]}"); done
    _as_dotfile_ask "${ask[@]}"
    for ((i = 0; i < ${#w[@]}; i += 4 + w[i + 3])); do agent "${w[@]:i:3}" "${w[@]:i+4:w[i + 3]}"; done
    ;;
  values)
    said=()
    for f in _as_effort_ok _as_auto_compact_ok _as_context_plan_ok _as_context_rescue_ok host; do
      host() { [[ "$1" =~ $_as_hostre ]]; }
      printf '%s\0' "$f"
      for w; do if "$f" "$w"; then put "$w" 1; else put "$w" 0; fi; done
      printf '\0'
    done
    printf '%s\0' contract
    read -r -a names <<<"$_as_contract_names"
    put names "${names[@]}"
    printf '\0%s\0' defaults
    put plan "$(_as_context_plan_default)"
    put rescue "$(_as_context_rescue_default)"
    put efforts "$(_as_effort_levels)"
    put auto-compact "$(_as_auto_compact_values)"
    printf '\0'
    ;;
esac
