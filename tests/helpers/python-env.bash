# shellcheck shell=bash
# asb's Python environment in a test's fake home (#504). The engine runs all of its Python
# in $HOME/.local/share/agent-sandbox/python-env (install.sh builds it), and refuses to
# start without one. A test's home gets one that points at the development environment's
# Python -- the python3 first on PATH, which environment.yml pins to 3.13 or newer -- laid
# out as install.sh lays it out: python-env/a/env (here a link to that Python's prefix),
# python-env/a/record (`python X.Y.Z`), python-env/current -> a. So every test runs the
# engine's real lookup and check. Sourced by common.bash and scripts/launch-probe.sh.

# dev_python -- DEV_PY_PREFIX and DEV_PY_VERSION: the development Python's prefix and
# version, asked once per bats run (cached in $BATS_RUN_TMPDIR, or per shell outside bats).
dev_python() {
  [[ -n "${DEV_PY_PREFIX:-}" && -n "${DEV_PY_VERSION:-}" ]] && return 0
  local cache="${BATS_RUN_TMPDIR:-}/dev-python" out
  if [[ -n "${BATS_RUN_TMPDIR:-}" && -s "$cache" ]]; then
    { read -r DEV_PY_PREFIX && read -r DEV_PY_VERSION; } <"$cache"
  else
    out="$(python3 -I -c 'import sys; print(sys.prefix); print("%d.%d.%d" % sys.version_info[:3])')" || return 1
    { read -r DEV_PY_PREFIX && read -r DEV_PY_VERSION; } <<<"$out"
    if [[ -n "${BATS_RUN_TMPDIR:-}" ]]; then
      printf '%s\n%s\n' "$DEV_PY_PREFIX" "$DEV_PY_VERSION" >"$cache.$$" && mv -f "$cache.$$" "$cache"
    fi
  fi
  export DEV_PY_PREFIX DEV_PY_VERSION
}

# python_env_in HOME -- HOME's asb Python environment, pointing at the development Python
python_env_in() { python_env_at "$1/.local/share/agent-sandbox"; }

# python_env_at DIR -- the same under DIR, asb's own directory (as AGENT_SANDBOX_HOME
# names it)
python_env_at() {
  local pe="$1/python-env"
  dev_python || return 1
  mkdir -p "$pe/a"
  ln -sfn "$DEV_PY_PREFIX" "$pe/a/env"
  printf 'python %s\n' "$DEV_PY_VERSION" >"$pe/a/record"
  ln -sfn a "$pe/current"
}
