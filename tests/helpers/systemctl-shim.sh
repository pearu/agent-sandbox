#!/usr/bin/env bash
# A stand-in for `systemctl --user` for the end-to-end installer test, so the
# installer runs to completion without a user systemd instance. Every call is
# appended to $SYSTEMCTL_SHIM_LOG; start/restart run the unit's ExecStart
# themselves as a background process whose pid is kept under
# $SYSTEMCTL_SHIM_STATE; is-active checks that pid; stop kills it.
set -u
: "${SYSTEMCTL_SHIM_LOG:?}" "${SYSTEMCTL_SHIM_STATE:?}"
printf '%s\n' "$*" >>"$SYSTEMCTL_SHIM_LOG"
args=("$@")
[[ ${args[0]-} == --user ]] && args=("${args[@]:1}")
cmd=${args[0]-}
unit=""
((${#args[@]} > 0)) && unit=${args[-1]}
# install.sh writes the unit under $HOME/.config (it ignores XDG_CONFIG_HOME),
# so read it from the same place -- CI sets XDG_CONFIG_HOME, which must not matter here.
unit_file="$HOME/.config/systemd/user/$unit"
pidfile="$SYSTEMCTL_SHIM_STATE/$unit.pid"

# stop_unit -- TERM the unit's process and wait for its end, as systemd's stop does (so a
# restart's new process finds the port free), KILLing it after systemd's default
# TimeoutStopSec, 90 s.
stop_unit() {
  [[ -f $pidfile ]] || return 0
  local pid t0=$SECONDS
  pid=$(cat "$pidfile")
  kill "$pid" 2>/dev/null || true
  while kill -0 "$pid" 2>/dev/null; do
    if ((SECONDS - t0 >= 90)); then
      kill -KILL "$pid" 2>/dev/null
      break
    fi
    sleep 0.05 # wait-ok: an event wait (the process's end), by the clock: systemd's stop
  done
  rm -f "$pidfile"
}

case $cmd in
  daemon-reload | enable | disable) exit 0 ;;
  is-enabled) exit 1 ;; # nothing is enabled, in particular no legacy unit
  stop) stop_unit ;;
  start | restart)
    [[ -f $unit_file ]] || {
      echo "systemctl-shim: no unit file $unit_file" >&2
      exit 5
    }
    stop_unit
    # ExecStart= may continue over lines ending in a backslash; %h is $HOME.
    exec_line=$(awk '/^ExecStart=/ { s = 1 } s { c = ($0 ~ /\\$/); sub(/\\$/, ""); printf "%s ", $0; if (!c) exit }' "$unit_file")
    exec_line=${exec_line#ExecStart=}
    exec_line=${exec_line//%h/$HOME}
    mkdir -p "$SYSTEMCTL_SHIM_STATE"
    # Unbuffered: a Python whose output is a file writes it out in blocks, so the log of a
    # proxy still running would be empty when a failed check reads it (proxy-diagnosis.sh).
    # shellcheck disable=SC2086  # the unit's command line is word-split, as systemd would
    PYTHONUNBUFFERED=1 nohup $exec_line >"$SYSTEMCTL_SHIM_STATE/$unit.log" 2>&1 &
    echo $! >"$pidfile"
    ;;
  is-active)
    [[ -f $pidfile ]] && kill -0 "$(cat "$pidfile")" 2>/dev/null
    ;;
  *) exit 0 ;;
esac
