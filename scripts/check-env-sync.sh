#!/usr/bin/env bash
# The environment sync the roles model's purpose texts tell every Implementer to run at
# its start (models/roles/roles/implementer.md, under agent-sandbox's own micromamba),
# run exactly as written on a clone of an environment, the way `asb --init` makes each
# Implementer's (`micromamba create --clone`). It must succeed. "environment.yml solves"
# is not enough: CI creates the environment from the file in every job, but a clone's
# history records every package as an explicit, exact-pinned request, and a sync can
# solve for the file and still fail on every clone. With `--prune` it did (T58).
#
#   scripts/check-env-sync.sh [--pinned] [MICROMAMBA]
#
# The source is the active environment ($CONDA_PREFIX); the clone goes in a throwaway
# directory and is removed. MICROMAMBA defaults to $MAMBA_EXE, else micromamba on PATH.
# --pinned runs it with the micromamba install.sh pins instead (MICROMAMBA_VERSION in
# install.sh.in): asb's own when it is installed and matches the pinned SHA-256,
# otherwise fetched from the release and checked against that sum. The sync solves, so
# this needs conda-forge.
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."

pinned=0
if [[ "${1:-}" == --pinned ]]; then
  pinned=1
  shift
fi
src="${CONDA_PREFIX:-}"
[[ -n "$src" && -d "$src/conda-meta" ]] || {
  echo "check-env-sync: no active environment to clone (\$CONDA_PREFIX)" >&2
  exit 2
}

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT

if ((pinned)); then
  # install.sh.in's own lines: the version, the release URL, the pinned sums
  eval "$(grep -E '^MICROMAMBA_(VERSION|URL)=' install.sh.in)"
  eval "$(sed -n '/^MICROMAMBA_SUMS="/,/"$/p' install.sh.in)"
  [[ -n "${MICROMAMBA_VERSION:-}" && -n "${MICROMAMBA_URL:-}" && -n "${MICROMAMBA_SUMS:-}" ]] || {
    echo "check-env-sync: install.sh.in's MICROMAMBA_VERSION, _URL or _SUMS not found" >&2
    exit 1
  }
  case "$(uname -m)" in
    x86_64 | amd64) asset=micromamba-linux-64 ;;
    aarch64 | arm64) asset=micromamba-linux-aarch64 ;;
    *)
      echo "check-env-sync: no pinned micromamba for $(uname -m)" >&2
      exit 2
      ;;
  esac
  sum="$(awk -v f="$asset" '$2 == f {print $1}' <<<"$MICROMAMBA_SUMS")"
  mm="${AGENT_SANDBOX_HOME:-$HOME/.local/share/agent-sandbox}/micromamba/bin/micromamba" # install.sh's $STATE_DIR
  if ! [[ -x "$mm" ]] || ! sha256sum -c --status - <<<"$sum  $mm" 2>/dev/null; then
    mm="$tmp/micromamba"
    curl -fsSL -o "$mm" "$MICROMAMBA_URL/$asset"
    sha256sum -c --status - <<<"$sum  $mm" || {
      echo "check-env-sync: $MICROMAMBA_URL/$asset does not match install.sh's pinned SHA-256 $sum" >&2
      exit 1
    }
    chmod 755 "$mm"
  fi
  echo "micromamba $MICROMAMBA_VERSION (install.sh's pin): $mm"
else
  mm="${1:-${MAMBA_EXE:-$(command -v micromamba || true)}}"
  [[ -n "$mm" && -x "$mm" ]] || {
    echo "check-env-sync: no micromamba (\$MAMBA_EXE, PATH, or name one)" >&2
    exit 2
  }
fi
echo "micromamba --version: $("$mm" --version)"

# The command, as the purpose text has it: one, in backquotes, at the clone's prefix
# shellcheck disable=SC2016 # backquotes, matched literally
mapfile -t cmds < <(grep -o '`micromamba env update [^`]*`' models/roles/roles/implementer.md | tr -d '`')
((${#cmds[@]} == 1)) || {
  echo "check-env-sync: implementer.md has ${#cmds[@]} micromamba sync commands, not one" >&2
  exit 1
}
cmd="${cmds[0]}"
[[ "$cmd" == *" -p .asb/impl/{n}/{envdir} "* ]] || {
  echo "check-env-sync: implementer.md's sync names no .asb/impl/{n}/{envdir}: $cmd" >&2
  exit 1
}
clone="$tmp/impl/1/.env"
cmd="${cmd/.asb\/impl\/\{n\}\/\{envdir\}/$clone}"
read -ra argv <<<"$cmd"
argv[0]="$mm"

echo "clone: $mm create -q -y --clone $src -p $clone"
"$mm" create -q -y --clone "$src" -p "$clone" >/dev/null
echo "sync, as implementer.md has it: ${cmds[0]}"
if ! "${argv[@]}"; then
  echo "check-env-sync: the purpose texts' environment sync fails on a clone of $src (micromamba $("$mm" --version))" >&2
  exit 1
fi
echo "ok: the sync works on a clone"
