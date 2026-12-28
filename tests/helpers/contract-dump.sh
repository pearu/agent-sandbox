#!/usr/bin/env bash
# contract-dump.sh ENGINE contract CASES   -- what the engine has of a profile's own file, as it plays the
#                                             answer's records (_as_contract_play)
# contract-dump.sh ENGINE values WORD...   -- which WORDs it takes for a host, and its list of the names
#                                             that such a record may have
# for tests/python/test_contract.py (#504; gone with the names, at Stage 5a). On stdout, NUL-ended: a
# case's name, then NAME COUNT VALUE... of each variable that is set and of `said`, then an empty name.
# CASES, NUL-ended: a case's name, COUNT, and as many records of it, NAME VALUE each.
# shellcheck disable=SC2034,SC2154 # the contract's variables: by dynamic scope
set -uo pipefail
# shellcheck source=/dev/null
source "$1"
what="$2"
shift 2

_as_msg() { said+=("$1"); }
_as_path_protected() { [[ "$1" == "$HOME"/.ssh ]]; } # connect's own rule, short

put() { (($# == 1)) || printf '%s\0' "$1" "$(($# - 1))" "${@:2}"; }

read -r -a NAMES <<<"$_as_contract_names"
SCALARS=" profile_command profile_login_renew profile_base_env profile_base_from profile_self_contained profile_project_env_set "

contract() { # NAME VALUE...
  local profile="${1##*/}" profile_home="$1" profile_base="" v
  local -a said=() _contract=("${@:2}")
  local "${NAMES[@]}"
  # as a profile's script could leave each: what the file adds to, and what it replaces
  for v in "${NAMES[@]}"; do if [[ "$SCALARS" == *" $v "* ]]; then printf -v "$v" %s ""; else eval "$v=()"; fi; done
  profile_command=script profile_login_renew=script profile_env_set=(SCRIPT=1) profile_channels=(script)
  printf '%s\0' "$1"
  _as_contract_play
  put status $?
  for v in "${NAMES[@]}"; do
    if [[ "$SCALARS" == *" $v "* ]]; then
      [[ -z "${!v}" ]] || put "$v" "${!v}"
    else
      local -n arr="$v"
      put "$v" ${arr[@]+"${arr[@]}"}
      unset -n arr
    fi
  done
  [[ -z "$profile_base" ]] || put profile_base "$profile_base"
  put said ${said[@]+"${said[@]}"}
  printf '\0'
}

case "$what" in
  contract)
    mapfile -d '' -t w <"$1"
    for ((i = 0; i < ${#w[@]}; i += 2 + 2 * w[i + 1])); do contract "${w[i]}" "${w[@]:i+2:2*w[i + 1]}"; done
    ;;
  values)
    printf '%s\0' host
    for w; do if [[ "$w" =~ $_as_hostre ]]; then put "$w" 1; else put "$w" 0; fi; done
    printf '\0%s\0' names
    put contract "${NAMES[@]}"
    printf '\0'
    ;;
esac
