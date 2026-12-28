#!/usr/bin/env bats
# The per-project .agent-sandbox file: parsing, the trust gate, and how it
# feeds --allow and [share-memory]. Stub bwrap, so these assert on the argv and
# the engine's messages, never a real sandbox.

setup() {
  load "$BATS_TEST_DIRNAME/../helpers/common"
  make_harness
  PROJ="$(cd "$H/proj" && pwd -P)"
  CFG="$H/home/.config/agent-sandbox"
  # Claude Code's scheme: every character outside [A-Za-z0-9-] becomes "-",
  # one for one (see _claude_project_slug and probes/slug-probe.sh).
  # shellcheck disable=SC2329 # called from the tests below
  slug() { printf '%s' "$1" | sed 's:[^A-Za-z0-9-]:-:g'; }
  C="$H/home/.claude"
  SBOX="$H/home/.local/state/agent-sandbox/claude/${PROJ//[^A-Za-z0-9-]/-}/default"
}

# A store's name: the path with "/" for "_", as the engine's _as_iso_slug.
slugify() {
  local s="${1//\//_}"
  printf '%s' "${s#_}"
}
# The role's own store of every project's state (#196). The harness runs `shared`, where
# memory is your native memory, bound back inside it.
projects_own() { printf '%s/projects/own/%s' "${1:-$SBOX}" "$(slugify "$C/projects")"; }

# Run `--trust` from inside the project, feeding $1 as the prompt answers.
run_trust() {
  local answers="$1"
  engine_cmd
  run bash -c '
    cd "$2" || exit 99
    printf "%b" "$3" | env -i HOME="$1/home" PATH="$1/bin:/usr/bin:/bin" USER=tester \
      AGENT_SANDBOX_SESSION_BASE="$1/base" "${@:4}" --profile claude --trust
  ' _ "$H" "$PROJ" "$answers" "${ENGINE_CMD[@]}"
}

# Run `--apply ARGS...` from inside the project, feeding $1 as the prompt answers; `-`
# for none at all (stdin closed).
run_apply() {
  local answers="$1"
  shift
  engine_cmd
  run bash -c '
    cd "$2" || exit 99
    h="$1" a="$3" n="$4"
    shift 4
    e=("${@:1:n}")
    shift "$n"
    if [ "$a" = - ]; then exec <&-; else exec < <(printf "%b" "$a"); fi
    env -i HOME="$h/home" PATH="$h/bin:/usr/bin:/bin" USER=tester \
      AGENT_SANDBOX_SESSION_BASE="$h/base" "${e[@]}" --profile claude --apply "$@"
  ' _ "$H" "$PROJ" "$answers" "${#ENGINE_CMD[@]}" "${ENGINE_CMD[@]}" "$@"
}

# Record approval of $1/.agent-sandbox the way the engine's --trust would.
trust() {
  local d="$1" t="$CFG/trust"
  mkdir -p "$t"
  sha256sum -- "$d/.agent-sandbox" | cut -d' ' -f1 \
    >"$t/$(printf '%s' "$d" | sha256sum | cut -d' ' -f1)"
}

@test "an unapproved dot-file refuses the launch, naming --trust, and grants nothing (#143)" {
  local other="$H/other-proj" om
  mkdir -p "$other"
  om="$H/home/.claude/projects/$(slug "$other")/memory"
  mkdir -p "$om"
  printf '[allow]\nevil.example\n[share-memory]\n%s\n' "$other" >"$PROJ/.agent-sandbox"
  run_engine -- asb --allow good.example claude --version
  [ "$status" -eq 1 ]
  [[ "$output" == *"has never been approved"*"--trust"* ]]
  [ ! -s "$H/argv" ]
  [[ "$output" == *"(asb --trust --yes approves it without asking)"* ]] # the way without a terminal
  [[ "$output" != *evil.example* ]]
}

@test "an approved dot-file adds its allow hosts and scopes memory to the current project" {
  printf '# my project policy\n[allow]\npypi.org\n.github.com   # for pip\n[share-memory]\n' >"$PROJ/.agent-sandbox"
  trust "$PROJ"
  mkdir -p "$H/home/.claude/projects/-other/memory"
  run_engine -- asb claude --version
  [ "$status" -eq 0 ]
  [[ "$output" == *"session allowlist:"*"pypi.org"*".github.com"* ]]
  argv_has --bind "$(projects_own)" "$C/projects"
  local mem
  mem="$C/projects/$(slug "$PROJ")/memory"
  argv_has --bind "$mem" "$mem" # this project's memory, bound back
  run ! argv_has --ro-bind "$C/projects/-other/memory" "$C/projects/-other/memory"
  # every project's state is the role's own store before this project's is bound inside it
  [ "$(argv_index "$(projects_own)")" -lt "$(argv_index "$mem")" ]
}

@test "share-memory lists other projects: their memory is bound read-only, the rest stay hidden" {
  local other="$H/other-proj" secret="$H/secret-proj"
  mkdir -p "$H/home/.claude/projects/$(slug "$other")/memory" "$H/home/.claude/projects/$(slug "$secret")/memory"
  printf '[share-memory]\n%s\n' "$other" >"$PROJ/.agent-sandbox"
  trust "$PROJ"
  run_engine -- asb claude --version
  [ "$status" -eq 0 ]
  argv_has --ro-bind "$H/home/.claude/projects/$(slug "$other")/memory" "$H/home/.claude/projects/$(slug "$other")/memory"
  run ! argv_has "$H/home/.claude/projects/$(slug "$secret")/memory"
  run ! argv_has --bind "$H/home/.claude/projects/$(slug "$other")/memory" "$H/home/.claude/projects/$(slug "$other")/memory"
}

@test "share-memory takes a wildcard: children with memory are shared, siblings and memory-less dirs are not" {
  # real project dirs under a parent, plus a look-alike sibling
  mkdir -p "$H/space/arrow" "$H/space/lib" "$H/space/scratch" "$H/space-other"
  mkdir -p "$H/home/.claude/projects/$(slug "$H/space/arrow")/memory"
  mkdir -p "$H/home/.claude/projects/$(slug "$H/space/lib")/memory"
  # scratch exists as a dir but has no memory; space-other is a sibling, not under space/
  mkdir -p "$H/home/.claude/projects/$(slug "$H/space-other")/memory"
  printf '[share-memory]\n%s/*\n' "$H/space" >"$PROJ/.agent-sandbox"
  trust "$PROJ"
  run_engine -- asb claude --version
  [ "$status" -eq 0 ]
  argv_has --ro-bind "$H/home/.claude/projects/$(slug "$H/space/arrow")/memory" "$H/home/.claude/projects/$(slug "$H/space/arrow")/memory"
  argv_has --ro-bind "$H/home/.claude/projects/$(slug "$H/space/lib")/memory" "$H/home/.claude/projects/$(slug "$H/space/lib")/memory"
  run ! argv_has "$H/home/.claude/projects/$(slug "$H/space/scratch")/memory" # dir exists, no memory
  run ! argv_has "$H/home/.claude/projects/$(slug "$H/space-other")/memory"   # sibling, not under space/
}

@test "a wildcard that matches nothing with memory warns" {
  mkdir -p "$H/empty"
  printf '[share-memory]\n%s/*\n' "$H/empty" >"$PROJ/.agent-sandbox"
  trust "$PROJ"
  run_engine -- asb claude --version
  [ "$status" -eq 0 ]
  [[ "$output" == *"matched no project with memory"* ]]
  argv_has --bind "$(projects_own)" "$C/projects" # other projects still out of view
}

@test "a share naming this project is dropped, not rebound read-only over its own memory" {
  # the memory must EXIST, or the bind would be skipped for absence and the test
  # would pass without exercising the guard at all
  mkdir -p "$H/home/.claude/projects/$(slug "$PROJ")/memory"
  printf '[share-memory]\n%s\n' "$PROJ" >"$PROJ/.agent-sandbox"
  trust "$PROJ"
  run_engine -- asb claude --version
  [ "$status" -eq 0 ]
  # the project stays writable; its memory must not also appear as a read-only bind
  argv_has --bind "$H/home/.claude/projects/$(slug "$PROJ")/memory" "$H/home/.claude/projects/$(slug "$PROJ")/memory" # memory on top of the transcripts store
  run ! argv_has --ro-bind "$H/home/.claude/projects/$(slug "$PROJ")/memory" "$H/home/.claude/projects/$(slug "$PROJ")/memory"
}

@test "a wildcard matching only this project shares nothing and does not warn" {
  mkdir -p "$H/home/.claude/projects/$(slug "$PROJ")/memory"
  printf '[share-memory]\n%s/*\n' "$(dirname "$PROJ")" >"$PROJ/.agent-sandbox"
  trust "$PROJ"
  run_engine -- asb claude --version
  [ "$status" -eq 0 ]
  [[ "$output" != *"matched no project with memory"* ]] # it did match; it was our own
  run ! argv_has --ro-bind "$H/home/.claude/projects/$(slug "$PROJ")/memory" "$H/home/.claude/projects/$(slug "$PROJ")/memory"
}

@test "an approved dot-file adds declared paths and [env] names to the sandbox" {
  mkdir -p "$H/ro-a" "$H/ro-b" "$H/rw-a"
  printf '[connect]\n%s/ro-a = read-only\n%s/ro-b = read-only\n%s/rw-a = read-write\n[env]\nCUDA_VISIBLE_DEVICES\nMY_TOOL\n' "$H" "$H" "$H" >"$PROJ/.agent-sandbox"
  trust "$PROJ"
  run_engine MY_TOOL=on CUDA_VISIBLE_DEVICES=1 -- asb claude --version
  [ "$status" -eq 0 ]
  argv_has --ro-bind "$H/ro-a" "$H/ro-a"
  argv_has --ro-bind "$H/ro-b" "$H/ro-b"
  argv_has --bind "$H/rw-a" "$H/rw-a"
  [ "$(setenv_value MY_TOOL)" = on ]
  [ "$(setenv_value CUDA_VISIBLE_DEVICES)" = 1 ]
}

@test "[env] in a project's file only forwards: a set or a refusal is the profile's, warned of at the review and ignored (#177)" {
  printf '[env]\nMY_TOOL\nPINNED = yes\n-HOME\n' >"$PROJ/.agent-sandbox"
  trust "$PROJ"
  run_engine MY_TOOL=on -- asb claude --version
  [ "$status" -eq 0 ]
  [ "$(setenv_value MY_TOOL)" = on ]
  run ! setenv_value PINNED
  run_review "$PROJ" --all # approved: the whole review shows every note (#491)
  # claude ignores it; the sshd profile, which lets a project set a variable, sets it (#335)
  [[ "$output" == *"[env] PINNED = yes: sets PINNED inside, for every role, under the profile sshd; ignored under claude, where a project's file only forwards"* ]]
  [[ "$output" == *"[env] -HOME: a project's file only forwards"* ]]
}

@test "[env] in a profile's dot-file sets, refuses and forwards; ~ in a value is HOME (#177)" {
  mkdir -p "$H/profiles2/other"
  printf ':\n' >"$H/profiles2/other/profile.sh"
  printf '[agent]\ncommand = true\n[env]\nFWD_ME\nPINNED = ~/pinned\n-NOPE\n' >"$H/profiles2/other/agent-sandbox"
  run_engine AGENT_SANDBOX_PROFILE_DIR="$H/profiles2" FWD_ME=1 -- agent-sandbox --profile other --exec true
  [ "$status" -eq 0 ]
  [ "$(setenv_value FWD_ME)" = 1 ]
  [ "$(setenv_value PINNED)" = "$H/home/pinned" ]
  # a refused name is not forwarded, whatever asks for it; the launch says so and goes on
  run_engine AGENT_SANDBOX_PROFILE_DIR="$H/profiles2" AGENT_SANDBOX_FORWARD=NOPE NOPE=x -- agent-sandbox --profile other --exec true
  [ "$status" -eq 0 ]
  [[ "$output" == *"not forwarding NOPE"* ]]
  run ! setenv_value NOPE
  # and the claude profile's own: the pins and the refusal it used to set in code
  run_engine -- asb claude --version
  [ "$(setenv_value DISABLE_AUTOUPDATER)" = 1 ]
  [ "$(setenv_value CLAUDE_CONFIG_DIR)" = "$H/home/.claude" ]
  run_engine AGENT_SANDBOX_FORWARD=CLAUDE_CODE_PROJECT_DIR_NAME CLAUDE_CODE_PROJECT_DIR_NAME=x -- asb claude --version
  [[ "$output" == *"not forwarding CLAUDE_CODE_PROJECT_DIR_NAME"* ]]
  run ! setenv_value CLAUDE_CODE_PROJECT_DIR_NAME
}

@test "a dot-file path declaration still goes through the secret-store refusal" {
  mkdir -p "$H/home/.aws"
  printf '[connect]\n%s/home/.aws = read-write\n' "$H" >"$PROJ/.agent-sandbox"
  trust "$PROJ"
  run_engine -- asb claude --version
  [ "$status" -ne 0 ]
  [ ! -s "$H/argv" ]
}

@test "a declaration on the command line and one in the dot-file combine: both paths bind" {
  mkdir -p "$H/env-rw" "$H/file-rw"
  printf '[connect]\n%s/file-rw = read-write\n' "$H" >"$PROJ/.agent-sandbox"
  trust "$PROJ"
  run_engine -- asb --connect "$H/env-rw = read-write" claude --version
  [ "$status" -eq 0 ]
  argv_has --bind "$H/env-rw" "$H/env-rw"
  argv_has --bind "$H/file-rw" "$H/file-rw"
}

@test "[conda] write and name are applied; name pins the env, write makes it writable" {
  local base="$H/conda"
  local env="$base/envs/proj-env"
  mkdir -p "$env/conda-meta" "$base/pkgs" "$H/pkgs"
  printf '[conda]\nname = proj-env\nwrite = 1\npkgs = %s/pkgs\n' "$H" >"$PROJ/.agent-sandbox"
  trust "$PROJ"
  run_engine MAMBA_ROOT_PREFIX="$base" -- asb claude --version
  [ "$status" -eq 0 ]
  [[ "$output" == *"using conda env 'proj-env' from .agent-sandbox"* ]]
  argv_has --ro-bind "$base" "$base"
  argv_has --bind "$env" "$env"
  [ "$(setenv_value CONDA_PREFIX)" = "$env" ]
  [ "$(setenv_value CONDA_PKGS_DIRS)" = "$H/pkgs,$base/pkgs" ]
  # PATH must agree with CONDA_PREFIX, or the pinned env's own tools are not
  # found inside. No env was active here, so its bin is prepended.
  [ "$(setenv_value PATH)" = "$env/bin:$H/bin:/usr/bin:/bin" ]
}

@test "[conda] a relative pkgs is the project's, like prefix: bound and in CONDA_PKGS_DIRS absolute" {
  # Reported from a roles project: `pkgs = .asb/scratch/conda-pkgs` reached
  # CONDA_PKGS_DIRS as written, and conda resolved it against its own cwd (the
  # Implementer's clone), giving .asb/scratch/.asb/scratch/conda-pkgs.
  local base="$H/conda"
  local env="$base/envs/proj-env" pkgs="$PROJ/.asb/scratch/conda-pkgs"
  mkdir -p "$env" "$base/pkgs"
  printf '[conda]\nname = proj-env\npkgs = .asb/scratch/conda-pkgs\n' >"$PROJ/.agent-sandbox"
  trust "$PROJ"
  run_engine MAMBA_ROOT_PREFIX="$base" -- asb claude --version
  [ "$status" -eq 0 ]
  [ -d "$pkgs" ]
  argv_has --bind "$pkgs" "$pkgs"
  [ "$(setenv_value CONDA_PKGS_DIRS)" = "$pkgs,$base/pkgs" ]
}

@test "[conda] name replaces the shell's active env on PATH, rather than shadowing it" {
  local base="$H/conda"
  local env="$base/envs/proj-env" active="$base/envs/shell-env"
  mkdir -p "$env/conda-meta" "$active" "$base/pkgs"
  printf '[conda]\nname = proj-env\n' >"$PROJ/.agent-sandbox"
  trust "$PROJ"
  # launched from a shell with shell-env active, the way conda leaves PATH
  run_engine CONDA_PREFIX="$active" CONDA_DEFAULT_ENV=shell-env CONDA_SHLVL=1 \
    PATH="$active/bin:$H/bin:/usr/bin:/bin" -- asb claude --version
  [ "$status" -eq 0 ]
  [ "$(setenv_value CONDA_PREFIX)" = "$env" ]
  [ "$(setenv_value CONDA_DEFAULT_ENV)" = "proj-env" ]
  # swapped in place: the pinned env's bin is where the active one was, and the
  # active env is gone rather than merely outranked
  [ "$(setenv_value PATH)" = "$env/bin:$H/bin:/usr/bin:/bin" ]
  [[ "$(setenv_value PATH)" != *"$active/bin"* ]]
  # and it is the pinned env that gets bound (read-only: write mode is off here)
  argv_has --ro-bind "$env" "$env"
  run ! argv_has --ro-bind "$active" "$active"

  # The case that actually bit: launched from conda's BASE env, where
  # CONDA_PREFIX is the base itself and PATH carries <base>/bin, not an
  # <base>/envs/<name>/bin. The base's bin must give way to the pinned env too,
  # or the dot-file's env is bound but none of its tools are on PATH.
  mkdir -p "$base/bin"
  run_engine CONDA_PREFIX="$base" CONDA_DEFAULT_ENV=base CONDA_SHLVL=1 \
    PATH="$base/bin:$H/bin:/usr/bin:/bin" -- asb claude --version
  [ "$status" -eq 0 ]
  [ "$(setenv_value CONDA_PREFIX)" = "$env" ]
  [ "$(setenv_value PATH)" = "$env/bin:$H/bin:/usr/bin:/bin" ]
  [[ "$(setenv_value PATH)" != *"$base/bin:"* ]]
}

@test "[conda] prefix not built yet, no env active: the conda base is bound read-only, so it can be created there" {
  # The hostb case: a shell with MAMBA_ROOT_PREFIX and no active env (CONDA_PREFIX
  # empty) launched a role whose prefix was an empty directory -- and found no conda.
  local base="$H/conda" pre="$PROJ/envs/x" pkgs="$H/home/.cache/agent-sandbox/conda-pkgs"
  mkdir -p "$base/condabin" "$base/pkgs" "$pre"
  printf '#!/bin/sh\n' >"$base/condabin/conda"
  chmod +x "$base/condabin/conda"
  printf '[conda]\nprefix = envs/x\n' >"$PROJ/.agent-sandbox"
  trust "$PROJ"
  run_engine MAMBA_ROOT_PREFIX="$base" -- asb claude --version
  [ "$status" -eq 0 ]
  [[ "$output" == *"conda prefix 'envs/x' is not a conda env yet (no conda-meta/ in $pre): the conda base $base is bound read-only, so it can be created there"* ]]
  argv_has --ro-bind "$base" "$base"
  argv_has --bind "$pkgs" "$pkgs"
  argv_has --tmpfs "$H/home/.conda"
  [ "$(setenv_value CONDA_PKGS_DIRS)" = "$pkgs,$base/pkgs" ]
  [ "$(setenv_value MAMBA_ROOT_PREFIX)" = "$base" ]
  [ "$(setenv_value PATH)" = "$base/condabin:$H/bin:/usr/bin:/bin" ]
  run ! setenv_value CONDA_PREFIX # no env is active, none is bound
  run ! argv_has --ro-bind "$pre" "$pre"
  # condabin already on PATH (a shell that ran conda's hook): not added twice
  run_engine MAMBA_ROOT_PREFIX="$base" PATH="$H/bin:$base/condabin:/usr/bin:/bin" -- asb claude --version
  [ "$status" -eq 0 ]
  [ "$(setenv_value PATH)" = "$H/bin:$base/condabin:/usr/bin:/bin" ]
  # no root-prefix variable at all: the base from `conda info --base`, conda on PATH
  # shellcheck disable=SC2016 # $1 $2 are the stub's own arguments
  printf '#!/bin/sh\n[ "$1 $2" = "info --base" ] && echo %s\n' "$base" >"$H/bin/conda"
  chmod +x "$H/bin/conda"
  run_engine -- asb claude --version
  [ "$status" -eq 0 ]
  [[ "$output" == *"the conda base $base is bound read-only, so it can be created there"* ]]
  argv_has --ro-bind "$base" "$base"
  [ "$(setenv_value CONDA_PKGS_DIRS)" = "$pkgs,$base/pkgs" ]
  run ! setenv_value MAMBA_ROOT_PREFIX
  # a name that is not under the base: the base too, so conda runs
  printf '[conda]\nname = nope\n' >"$PROJ/.agent-sandbox"
  trust "$PROJ"
  run_engine MAMBA_ROOT_PREFIX="$base" -- asb claude --version
  [ "$status" -eq 0 ]
  [[ "$output" == *"conda env 'nope' not found under $base/envs: the conda base $base is bound read-only, so conda runs"* ]]
  argv_has --ro-bind "$base" "$base"
}

@test "[conda] a prefix longer than 255 bytes is refused under the host's base too, by name or by path: binaries installed there would break" {
  local base="$H/conda" long
  long="$(printf 'x%.0s' $(seq 1 $((256 - ${#base} - 6))))" # <base>/envs/<long> is 256
  mkdir -p "$base/envs/$long/conda-meta"
  printf '[conda]\nname = %s\n' "$long" >"$PROJ/.agent-sandbox"
  trust "$PROJ"
  run_engine MAMBA_ROOT_PREFIX="$base" -- asb claude --version
  [ "$status" -ne 0 ]
  [[ "$output" == *".agent-sandbox: [conda] name = $long: the conda prefix $base/envs/$long is 256 bytes, longer than 255: conda packages' binaries are relocated through a 255-byte placeholder, so binaries installed there would break -- use a shorter path, or ask for the feature at https://github.com/pearu/agent-sandbox/issues"* ]]
  [ ! -s "$H/argv" ]
  printf '[conda]\nprefix = %s\n' "$base/envs/$long" >"$PROJ/.agent-sandbox"
  trust "$PROJ"
  run_engine MAMBA_ROOT_PREFIX="$base" -- asb claude --version
  [ "$status" -ne 0 ]
  [[ "$output" == *".agent-sandbox: [conda] prefix = $base/envs/$long: the conda prefix $base/envs/$long is 256 bytes"* ]]
  # counted in bytes, as the placeholder is: 255 characters, 256 bytes (é is two)
  local u="${long%xx}é"
  mkdir -p "$base/envs/$u/conda-meta"
  printf '[conda]\nprefix = %s\n' "$base/envs/$u" >"$PROJ/.agent-sandbox"
  trust "$PROJ"
  run_engine MAMBA_ROOT_PREFIX="$base" LANG=C.UTF-8 -- asb claude --version
  [ "$status" -ne 0 ]
  [[ "$output" == *"the conda prefix $base/envs/$u is 256 bytes, longer than 255"* ]]
  # 255 is fine
  mkdir -p "$base/envs/${long%x}/conda-meta"
  printf '[conda]\nprefix = %s\n' "$base/envs/${long%x}" >"$PROJ/.agent-sandbox"
  trust "$PROJ"
  run_engine MAMBA_ROOT_PREFIX="$base" -- asb claude --version
  [ "$status" -eq 0 ]
  [ "$(setenv_value CONDA_PREFIX)" = "$base/envs/${long%x}" ]
}

# agent-sandbox's own micromamba, as install.sh leaves it in the fake HOME: the binary
# (a stub: the engine only binds its directory) and the empty conda root.
fake_micromamba() {
  MM="$H/home/.local/share/agent-sandbox/micromamba/bin"
  ROOT="$H/home/.local/share/agent-sandbox/conda"
  PENVS="$ROOT/envs/$(project_env_dir "$PROJ")" # this project's environments under the root
  mkdir -p "$MM" "$ROOT"
  printf '#!/bin/sh\n' >"$MM/micromamba"
  chmod +x "$MM/micromamba"
}

# No conda base on the host -- and a CI runner has conda on PATH, so these stubs find none.
no_host_conda() {
  printf '#!/bin/sh\nexit 1\n' >"$H/bin/conda" && printf '#!/bin/sh\nexit 1\n' >"$H/bin/mamba"
  chmod +x "$H/bin/conda" "$H/bin/mamba"
}

@test "[conda] no conda on the host and no choice made: agent-sandbox's micromamba, and a refusal naming install.sh when it is not installed" {
  local pre="$PROJ/envs/x"
  mkdir -p "$pre"
  no_host_conda
  printf '[conda]\nprefix = envs/x\n' >"$PROJ/.agent-sandbox"
  trust "$PROJ"
  run_engine -- asb claude --version
  [ "$status" -ne 0 ]
  [[ "$output" == *"conda base = sandbox (default: no conda on this host), but agent-sandbox's micromamba is not installed ($H/home/.local/share/agent-sandbox/micromamba/bin/micromamba):"* ]]
  [[ "$output" == *"run install.sh, which installs it"* ]]
  fake_micromamba
  run_engine -- asb claude --version
  [ "$status" -eq 0 ]
  [[ "$output" == *"conda prefix 'envs/x' is not a conda env yet (no conda-meta/ in $pre): agent-sandbox's conda root $ROOT is bound read-only, so it can be created there"* ]]
  argv_has --ro-bind "$ROOT" "$ROOT"
  argv_has --ro-bind "$MM" "$MM"
  [ "$(setenv_value MAMBA_ROOT_PREFIX)" = "$ROOT" ]
  [ "$(setenv_value PATH)" = "$MM:$H/bin:/usr/bin:/bin" ]
}

@test "[conda] base = sandbox: micromamba and its root read-only, the env in the project's directory under the root, and nothing of the host's conda" {
  fake_micromamba
  local base="$H/conda" active="$H/conda/envs/shell-env" env="$PENVS/proj-env"
  local pkgs="$H/home/.cache/agent-sandbox/conda-pkgs"
  mkdir -p "$base/pkgs" "$active/bin" "$env/conda-meta"
  # the name at the root's envs/ itself, and another project's of that name: neither is this one
  mkdir -p "$ROOT/envs/proj-env/conda-meta" "$ROOT/envs/-elsewhere/proj-env/conda-meta"
  printf '[conda]\nbase = sandbox\nname = proj-env\n' >"$PROJ/.agent-sandbox"
  trust "$PROJ"
  # launched from a shell with a host env active, the way conda leaves it
  run_engine MAMBA_ROOT_PREFIX="$base" CONDA_PREFIX="$active" CONDA_DEFAULT_ENV=shell-env CONDA_SHLVL=1 \
    PATH="$active/bin:$base/condabin:$H/bin:/usr/bin:/bin" -- asb claude --version
  [ "$status" -eq 0 ]
  [[ "$output" == *"using conda env 'proj-env' from .agent-sandbox"* ]]
  argv_has --ro-bind "$ROOT" "$ROOT"
  argv_has --ro-bind "$MM" "$MM"
  argv_has --ro-bind "$env" "$env" # read-only: write is off
  # the root before the env inside it, or the root's bind would hide the env's
  [ "$(argv_index "$ROOT")" -lt "$(argv_index "$env")" ]
  [ "$(setenv_value CONDA_PREFIX)" = "$env" ]
  [ "$(setenv_value CONDA_DEFAULT_ENV)" = proj-env ]
  [ "$(setenv_value MAMBA_ROOT_PREFIX)" = "$ROOT" ]
  [ "$(setenv_value CONDA_PKGS_DIRS)" = "$pkgs" ]
  # micromamba first, the env's bin where the host's active env was
  [ "$(setenv_value PATH)" = "$MM:$env/bin:$H/bin:/usr/bin:/bin" ]
  # the host's conda: not bound, not named
  run ! grep -qF "$base" "$H/argv"
  run ! setenv_value CONDA_SHLVL
  # write = 1 makes the env read-write, as under the host's conda
  printf '[conda]\nbase = sandbox\nname = proj-env\nwrite = 1\n' >"$PROJ/.agent-sandbox"
  trust "$PROJ"
  run_engine MAMBA_ROOT_PREFIX="$base" -- asb claude --version
  [ "$status" -eq 0 ]
  argv_has --bind "$env" "$env"
  # an env active in the shell and none named: the host's env stays outside, micromamba is in
  printf '[conda]\nbase = sandbox\n' >"$PROJ/.agent-sandbox"
  trust "$PROJ"
  run_engine MAMBA_ROOT_PREFIX="$base" CONDA_PREFIX="$active" CONDA_DEFAULT_ENV=shell-env \
    PATH="$active/bin:$H/bin:/usr/bin:/bin" -- asb claude --version
  [ "$status" -eq 0 ]
  argv_has --ro-bind "$ROOT" "$ROOT"
  argv_has --ro-bind "$MM" "$MM"
  run ! grep -qF "$base" "$H/argv"
  run ! setenv_value CONDA_PREFIX
  [ "$(setenv_value PATH)" = "$MM:$H/bin:/usr/bin:/bin" ]
}

@test "[conda] the environment that is active inside is the file's, whatever its path ends in and whatever the profile's script sets; one that is left outside is named by no variable, under native too" {
  fake_micromamba
  local active="$H/conda/envs/shell-env" of="$H/profiles2"
  mkdir -p "$active/conda-meta" "$PROJ/env=/conda-meta" "$of"
  cp -r "$REPO_ROOT/profiles/claude" "$of/claude"
  printf 'CONDA_PREFIX=/elsewhere _line_env=()\n' >>"$of/claude/profile.sh"
  local -a shell=(AGENT_SANDBOX_PROFILE_DIR="$of" MAMBA_ROOT_PREFIX="$H/conda" CONDA_PREFIX="$active" CONDA_DEFAULT_ENV=shell-env CONDA_SHLVL=1)
  printf '[conda]\nprefix = env=\n' >"$PROJ/.agent-sandbox"
  trust "$PROJ"
  run_engine "${shell[@]}" -- asb claude --version
  [ "$status" -eq 0 ]
  [ "$(setenv_value CONDA_PREFIX)" = "$PROJ/env=" ]
  [ "$(setenv_value CONDA_SHLVL)" = 1 ]
  argv_has --ro-bind "$PROJ/env=" "$PROJ/env="
  printf '[conda]\nbase = sandbox\n' >"$PROJ/.agent-sandbox"
  trust "$PROJ"
  TEST_PRESET="" run_engine "${shell[@]}" -- asb --preset native claude --version
  [ "$status" -eq 0 ]
  argv_has --setenv MAMBA_ROOT_PREFIX "$ROOT"
  run ! grep -xE 'CONDA_(PREFIX|DEFAULT_ENV|SHLVL)' "$H/argv"
}

@test "[conda] base = sandbox, the old layout: a declaration of <root>/envs/NAME is refused naming the project's new path; a name built there is not found, and the message says where it went" {
  fake_micromamba
  mkdir -p "$ROOT/envs/dev/conda-meta"
  printf '[conda]\nbase = sandbox\nprefix = %s\n[connect]\n%s/ = copy-on-write\n' "$ROOT/envs/dev" "$ROOT/envs/dev" >"$PROJ/.agent-sandbox"
  trust "$PROJ"
  run_engine -- asb claude --version
  [ "$status" -ne 0 ]
  [[ "$output" == *"refusing '$ROOT/envs/dev/' ('$ROOT/envs/dev' is inside the sandbox's own control plane '$H/home/.local/share/agent-sandbox'), in every mode -- that is where agent-sandbox once kept a conda environment; this project's dev is now $PENVS/dev: change the lines naming the old path to it (the prefix too), build or move the environment there, and approve the file again (asb --trust)."* ]]
  [ ! -s "$H/argv" ]
  printf '[conda]\nbase = sandbox\nname = dev\n' >"$PROJ/.agent-sandbox"
  trust "$PROJ"
  run_engine -- asb claude --version
  [ "$status" -eq 0 ]
  [[ "$output" == *"conda env 'dev' not found under $PENVS"* ]]
  [[ "$output" == *"$ROOT/envs/dev is where agent-sandbox once kept it; a project's environments are now in a directory of its own: rebuild it at $PENVS/dev, or move it there"* ]]
  run ! setenv_value CONDA_PREFIX
}

@test "[conda] base: the shell's AGENT_SANDBOX_CONDA_BASE wins, the file's default is install.sh's answer, host with no conda falls back" {
  fake_micromamba
  local base="$H/conda"
  mkdir -p "$base/envs/proj-env/conda-meta" "$PENVS/proj-env/conda-meta"
  printf '[conda]\nname = proj-env\n' >"$PROJ/.agent-sandbox"
  trust "$PROJ"
  # no file, a host base: the host's, as before
  run_engine MAMBA_ROOT_PREFIX="$base" -- asb claude --version
  [ "$status" -eq 0 ]
  argv_has --ro-bind "$base" "$base"
  [ "$(setenv_value CONDA_PREFIX)" = "$base/envs/proj-env" ]
  run ! argv_has --ro-bind "$MM" "$MM"
  # the global file says sandbox
  mkdir -p "$CFG"
  echo sandbox >"$CFG/conda"
  run_engine MAMBA_ROOT_PREFIX="$base" -- asb claude --version
  [ "$status" -eq 0 ]
  [ "$(setenv_value CONDA_PREFIX)" = "$PENVS/proj-env" ]
  argv_has --ro-bind "$MM" "$MM"
  run ! argv_has --ro-bind "$base" "$base"
  # the shell's variable wins over the file
  run_engine MAMBA_ROOT_PREFIX="$base" AGENT_SANDBOX_CONDA_BASE=host -- asb claude --version
  [ "$status" -eq 0 ]
  [ "$(setenv_value CONDA_PREFIX)" = "$base/envs/proj-env" ]
  run ! argv_has --ro-bind "$MM" "$MM"
  # the dot-file's base wins over the file, and the shell's over the dot-file
  echo host >"$CFG/conda"
  printf '[conda]\nbase = sandbox\nname = proj-env\n' >"$PROJ/.agent-sandbox"
  trust "$PROJ"
  run_engine MAMBA_ROOT_PREFIX="$base" -- asb claude --version
  [ "$(setenv_value CONDA_PREFIX)" = "$PENVS/proj-env" ]
  run_engine MAMBA_ROOT_PREFIX="$base" AGENT_SANDBOX_CONDA_BASE=host -- asb claude --version
  [ "$(setenv_value CONDA_PREFIX)" = "$base/envs/proj-env" ]
  # host, but the host has no conda: said, and the sandbox's is used
  printf '[conda]\nbase = host\nname = proj-env\n' >"$PROJ/.agent-sandbox"
  trust "$PROJ"
  no_host_conda
  run_engine -- asb claude --version
  [ "$status" -eq 0 ]
  [[ "$output" == *"[conda] base says host, but this host has no conda"*"agent-sandbox's micromamba is used"* ]]
  [ "$(setenv_value CONDA_PREFIX)" = "$PENVS/proj-env" ]
}

@test "[conda:<glob>] base = sandbox applies to that role only" {
  fake_micromamba
  local base="$H/conda"
  mkdir -p "$base/envs/proj-env/conda-meta" "$PENVS/proj-env/conda-meta"
  printf '[conda]\nname = proj-env\n[conda:gh-*]\nbase = sandbox\n[conda:default]\nbase = host\n' >"$PROJ/.agent-sandbox"
  trust "$PROJ"
  run_engine MAMBA_ROOT_PREFIX="$base" -- asb --role gh-fix-1 claude --version
  [ "$status" -eq 0 ]
  [ "$(setenv_value CONDA_PREFIX)" = "$PENVS/proj-env" ]
  argv_has --ro-bind "$MM" "$MM"
  run_engine MAMBA_ROOT_PREFIX="$base" -- asb claude --version
  [ "$status" -eq 0 ]
  [ "$(setenv_value CONDA_PREFIX)" = "$base/envs/proj-env" ]
  run ! argv_has --ro-bind "$MM" "$MM"
}

@test "--check names whose conda a role gets" {
  fake_micromamba
  local base="$H/conda"
  mkdir -p "$base/envs"
  printf '[conda]\nbase = sandbox\n' >"$PROJ/.agent-sandbox"
  trust "$PROJ"
  run_engine MAMBA_ROOT_PREFIX="$base" -- asb --check
  [ "$status" -eq 0 ]
  [[ "$output" == *"conda: agent-sandbox's micromamba, root ~/.local/share/agent-sandbox/conda -- [conda] base"* ]]
  rm "$MM/micromamba"
  run_engine MAMBA_ROOT_PREFIX="$base" -- asb --check
  [[ "$output" == *"root ~/.local/share/agent-sandbox/conda (NOT INSTALLED: a launch with conda refuses; run install.sh)"* ]]
  printf '[conda]\nbase = host\n' >"$PROJ/.agent-sandbox"
  trust "$PROJ"
  run_engine MAMBA_ROOT_PREFIX="$base" -- asb --check
  [ "$status" -eq 0 ]
  [[ "$output" == *"conda: the host's at $base (conda) -- [conda] base"* ]]
}

@test "[net] mode from an approved dot-file selects the network mode; AGENT_SANDBOX_NET wins; unknown values are ignored and unapproved files refused" {
  printf '[net]\nmode = none\n' >"$PROJ/.agent-sandbox"
  run_engine -- asb claude --version # not yet approved: refused, nothing applied
  [ "$status" -eq 1 ]
  [[ "$output" == *"has never been approved"*"--trust"* ]]
  [ ! -s "$H/argv" ]
  trust "$PROJ"
  run_engine -- asb claude --version
  [ "$status" -eq 0 ]
  [[ "$output" == *"using [net] mode = none from .agent-sandbox"* ]]
  run ! argv_has --share-net
  run ! setenv_value HTTPS_PROXY
  run_engine AGENT_SANDBOX_NET=proxy -- asb claude --version # the shell's knob wins
  [ "$status" -eq 0 ]
  [[ "$output" == *"AGENT_SANDBOX_NET=proxy is used, and not [net] mode = none of .agent-sandbox"* ]]
  argv_has --share-net
  [[ "$(setenv_value HTTPS_PROXY)" =~ ^http://[0-9a-f]{32}:x@127\.0\.0\.1:8888$ ]]
  printf '[net]\nmode = bogus\n' >"$PROJ/.agent-sandbox"
  trust "$PROJ"
  run_engine -- asb claude --version
  [ "$status" -eq 0 ]
  [[ "$(setenv_value HTTPS_PROXY)" =~ ^http://[0-9a-f]{32}:x@127\.0\.0\.1:8888$ ]]
  [[ "$output" != *"unknown"* ]]
  run_review
  [[ "$output" == *"[net] mode 'bogus' unknown"* ]]
}

@test "editing an approved dot-file refuses to launch until it is re-reviewed; the edit never applies unreviewed" {
  printf '[allow]\npypi.org\n' >"$PROJ/.agent-sandbox"
  trust "$PROJ"
  run_engine -- asb claude --version
  [[ "$output" == *"session allowlist: pypi.org"* ]]
  printf '[allow]\npypi.org\nevil.example\n' >"$PROJ/.agent-sandbox" # the agent could do this
  run_engine -- asb claude --version
  [ "$status" -eq 1 ]
  [[ "$output" == *"has changed since you approved it"*"--trust"* ]]
  [[ "$output" != *"allowlist:"*evil.example* ]]
  [ ! -s "$H/argv" ] # bwrap never ran
  run_trust 'y\n'    # the user reviews the new content and approves it
  [ "$status" -eq 0 ]
  run_engine -- asb claude --version
  [ "$status" -eq 0 ]
  [[ "$output" == *"session allowlist:"*"evil.example"* ]]
}

@test "deleting an approved dot-file refuses to launch (the defaults could be wider); --trust can forget the approval" {
  local other="$H/other-proj" om
  mkdir -p "$other"
  om="$H/home/.claude/projects/$(slug "$other")/memory"
  mkdir -p "$om"
  # a policy that DIFFERS from the default, so "the dot-file applied" and "the
  # default applied" stay distinguishable: it shares another project's memory
  printf '[share-memory]\n%s\n' "$other" >"$PROJ/.agent-sandbox"
  trust "$PROJ"
  run_engine -- asb claude --version
  [ "$status" -eq 0 ]
  argv_has --bind "$(projects_own)" "$C/projects"
  argv_has --ro-bind "$om" "$om" # the approved share is granted
  rm "$PROJ/.agent-sandbox"      # the agent could do this; falling back to defaults must not be silent
  run_engine -- asb claude --version
  [ "$status" -eq 1 ]
  [[ "$output" == *"approved .agent-sandbox is missing"*"--trust"* ]]
  [ ! -s "$H/argv" ]
  run_trust 'n\n' # keep the approval: still refused
  [ "$status" -eq 0 ]
  [[ "$output" == *"one was approved earlier"*"kept"* ]]
  run_engine -- asb claude --version
  [ "$status" -eq 1 ]
  run_trust 'y\n' # forget it: the defaults apply again, knowingly
  [ "$status" -eq 0 ]
  [[ "$output" == *"approval forgotten"* ]]
  run_engine -- asb claude --version
  [ "$status" -eq 0 ]
  # the defaults apply again, knowingly: other projects still out of view, since that
  # is the default, but the share the dot-file used to grant is gone
  argv_has --bind "$(projects_own)" "$C/projects"
  run ! argv_has --ro-bind "$om" "$om"
}

@test "a launch says nothing of the network mode that its approved file gives, one that widens or one that narrows" {
  # (seccomp `on` is not tried here: the harness has no compiled filter, and asking for one without it refuses)
  local f
  for f in '[net]\nmode = open\n[seccomp]\nmode = off\n' '[net]\nmode = none\n'; do
    # shellcheck disable=SC2059 # its newlines
    printf "$f" >"$PROJ/.agent-sandbox"
    trust "$PROJ"
    run_engine AGENT_SANDBOX_VERBOSE= -- asb claude --version
    [ "$status" -eq 0 ]
    [[ "$output" != *"allowlist is off"* && "$output" != *"filter is off"* && "$output" != *"using [net] mode"* ]]
  done
}

@test "[seccomp] mode: an approved file turns the filter on; the shell knob wins; unapproved grants nothing" {
  local SC="$H/seccomp"
  mkdir -p "$SC"
  printf 'not-a-real-bpf' >"$SC/$(uname -m).bpf"
  printf '[seccomp]\nmode = on\n' >"$PROJ/.agent-sandbox"
  trust "$PROJ"
  run_engine AGENT_SANDBOX_SECCOMP_DIR="$SC" -- asb claude --version
  [ "$status" -eq 0 ]
  argv_has --seccomp 10
  [[ "$output" == *"using [seccomp] mode = on from .agent-sandbox"* ]]
  # an explicit knob in the launching shell wins, as it does for [net] mode
  run_engine AGENT_SANDBOX_SECCOMP=off AGENT_SANDBOX_SECCOMP_DIR="$SC" -- asb claude --version
  [ "$status" -eq 0 ]
  [[ "$output" == *"AGENT_SANDBOX_SECCOMP=off is used, and not [seccomp] mode = on of .agent-sandbox"* ]]
  run ! argv_has --seccomp
  # ...and without approval the file asks for nothing: a file never approved refuses
  # the launch (#143), so its `mode = off` never takes the filter away.
  printf '[seccomp]\nmode = off\n' >"$PROJ/.agent-sandbox"
  rm -f "$CFG/trust/$(printf '%s' "$PROJ" | sha256sum | cut -d' ' -f1)"*
  run_engine AGENT_SANDBOX_SECCOMP_DIR="$SC" -- asb claude --version
  [ "$status" -eq 1 ]
  [[ "$output" == *"has never been approved"*"--trust"* ]]
  [ ! -s "$H/argv" ]
  [[ "$output" != *"using [seccomp] mode"* ]]
}

@test "[seccomp] mode: off is accepted; an unknown value or a malformed line is reported and leaves the default on" {
  local SC="$H/seccomp"
  mkdir -p "$SC"
  printf 'not-a-real-bpf' >"$SC/$(uname -m).bpf"
  printf '[seccomp]\nmode = off\n' >"$PROJ/.agent-sandbox"
  trust "$PROJ"
  run_engine AGENT_SANDBOX_SECCOMP_DIR="$SC" -- asb claude --version
  [ "$status" -eq 0 ]
  # ...and the engine says it took the value from the file. The filter is on by
  # default, so its absence here is already the file's doing; the message is
  # what proves WHICH line did it rather than some other path to the same argv.
  [[ "$output" == *"using [seccomp] mode = off from .agent-sandbox"* ]]
  run ! argv_has --seccomp
  printf '[seccomp]\nmode = default\n' >"$PROJ/.agent-sandbox"
  trust "$PROJ"
  run_engine AGENT_SANDBOX_SECCOMP_DIR="$SC" -- asb claude --version
  [ "$status" -eq 0 ] # ignored, not fatal: the file is data, the launch goes on
  # "ignored" means the built-in default stands, and that default is ON. A
  # malformed line must not read as `off` -- that would be a project file
  # switching the filter off by being wrong, the one outcome nobody asked for.
  argv_has --seccomp 10
  run_review
  [[ "$output" == *"[seccomp] mode 'default' unknown (on|off)"* ]]
  printf '[seccomp]\non\n' >"$PROJ/.agent-sandbox" # a list line, not key = value
  trust "$PROJ"
  run_engine AGENT_SANDBOX_SECCOMP_DIR="$SC" -- asb claude --version
  [ "$status" -eq 0 ]
  argv_has --seccomp 10
  run_review
  [[ "$output" == *"[seccomp] expects 'key = value'"* ]]
  printf '[seccomp]\nprofile = paranoid\n' >"$PROJ/.agent-sandbox"
  trust "$PROJ"
  run_engine AGENT_SANDBOX_SECCOMP_DIR="$SC" -- asb claude --version
  argv_has --seccomp 10
  run_review
  [[ "$output" == *"unknown [seccomp] key 'profile'"* ]]
}

@test "a role's [net] mode that is none of the four is no line: the role has the file's own mode" {
  printf '[net]\nmode = none\n[net:a]\nmode = zz\n' >"$PROJ/.agent-sandbox"
  trust "$PROJ"
  run_engine -- asb --role a claude --version
  [ "$status" -eq 0 ]
  [[ "$output" == *"using [net] mode = none from .agent-sandbox"* ]]
  run ! argv_has --share-net
  run_review
  [[ "$output" == *"[net:a] mode 'zz' unknown (proxy|strict|open|none); ignoring"* ]]
}

@test "an all entry keeps every project's state in view: projects = read-write" {
  printf '[share-memory]\nall\n' >"$PROJ/.agent-sandbox"
  trust "$PROJ"
  run_engine -- asb claude --version
  [ "$status" -eq 0 ]
  run ! grep -qF "$(projects_own)" "$H/argv"
  # and a project's own [connect] overrides the sugar
  printf '[share-memory]\nall\n[connect]\nprojects = own\n' >"$PROJ/.agent-sandbox"
  trust "$PROJ"
  run_engine -- asb claude --version
  [ "$status" -eq 0 ]
  argv_has --bind "$(projects_own)" "$C/projects"
}

@test "other projects are out of view with no dot-file present; unknown sections warn at the review" {
  run_engine -- asb claude --version
  [ "$status" -eq 0 ]
  argv_has --bind "$(projects_own)" "$C/projects"
  # parsing feedback
  printf '[allow]\nok.example\n[bogus]\nx\n' >"$PROJ/.agent-sandbox"
  trust "$PROJ"
  run_engine -- asb claude --version
  [[ "$output" != *"[bogus]"* ]]
  run_review
  [[ "$output" == *"unknown section [bogus]"* ]]
}

# The constraints the broker loaded the key with: the `-h` arguments ssh-add was given.
ssh_constraints() { grep -A1 -x -- -h "$H/ssh-add.log" | grep -vx -e -h -e -- | sort | paste -sd' '; }

@test "[ssh]: an approved file's hosts reach the broker with --ssh's, one list; a bad host is said at the review and ignored" {
  make_ssh_stubs
  printf '[ssh]\ngithub.com\ngit@gitlab.example\nmy-alias\n-oProxyCommand=x\ntwo words\n' >"$PROJ/.agent-sandbox"
  run_review
  [[ "$output" == *"[ssh] github.com: SSH to it as you, signed with your key through the broker, for every role"*"approve this"* ]]
  [[ "$output" == *"[ssh] git@gitlab.example: SSH to it as you"* ]]
  [[ "$output" == *"[ssh] bad host '-oProxyCommand=x'"*"; ignoring"* ]]
  [[ "$output" == *"[ssh] bad host 'two words'"* ]]
  run_engine -- asb claude --version # not approved: refused, and no agent started
  [ "$status" -ne 0 ]
  [ ! -s "$H/ssh-add.log" ]
  trust "$PROJ"
  run_engine -- asb --ssh flag.example claude --version
  [ "$status" -eq 0 ]
  [ "$(ssh_constraints)" = "flag.example git@gitlab.example github.com my-alias" ]
  sock="$(setenv_value SSH_AUTH_SOCK)"
  [[ "$sock" == */agent.sock ]] && argv_has --bind "$sock" "$sock"
  run ! grep -q ProxyCommand "$H/ssh-add.log"
  # a host both name is constrained once
  : >"$H/ssh-add.log"
  run_engine -- asb --ssh github.com claude --version
  [ "$(ssh_constraints)" = "git@gitlab.example github.com my-alias" ]
  # --ssh-key and --ssh-timeout apply to the file's hosts: they are the launch's
  : >"$H/ssh-add.log"
  : >"$H/other-key"
  run_engine -- asb --ssh-key "$H/other-key" --ssh-timeout 5m claude --version
  [ "$status" -eq 0 ]
  grep -qx -- "$H/other-key" "$H/ssh-add.log"
  grep -qx -- 5m "$H/ssh-add.log"
}

@test "[ssh]: no file, no flag, no broker; --ssh-unrestricted wins over the file's hosts, and says so" {
  make_ssh_stubs
  run_engine -- asb claude --version
  [ "$status" -eq 0 ]
  [ ! -s "$H/ssh-add.log" ]
  run ! argv_has --setenv SSH_AUTH_SOCK
  printf '[ssh]\ngithub.com\n' >"$PROJ/.agent-sandbox"
  trust "$PROJ"
  run_engine -- asb --ssh-unrestricted claude --version
  [ "$status" -eq 0 ]
  [[ "$output" == *"--ssh-unrestricted: the key is loaded without a constraint, so the .agent-sandbox [ssh] hosts (github.com) are reachable with the rest"* ]]
  [ -s "$H/ssh-add.log" ]
  [ -z "$(ssh_constraints)" ]
}

@test "--trust reviews and approves the file, offers to git-ignore it, and never launches the agent" {
  git init -q "$PROJ"
  printf '[allow]\npypi.org\n' >"$PROJ/.agent-sandbox"
  run_trust 'y\ny'
  [ "$status" -eq 0 ]
  [[ "$output" == *"[allow]"* && "$output" == *pypi.org* ]] # shown for review
  [[ "$output" == *"approved."* ]]
  [ ! -s "$H/argv" ] # bwrap never ran
  [ -f "$CFG/trust/$(printf '%s' "$PROJ" | sha256sum | cut -d' ' -f1)" ]
  grep -q '/.agent-sandbox' "$PROJ/.git/info/exclude"
  # and now the engine honours it
  run_engine -- asb claude --version
  [[ "$output" == *"session allowlist: pypi.org"* ]]
}

@test "--trust refuses a file with control characters (nothing can hide a line from the review) and shows what prints as it is" {
  printf '[allow]\npypi.org\n\033[8m[rw]\n/\033[0m\n' >"$PROJ/.agent-sandbox" # an ESC sequence would conceal the [rw] line
  run_trust 'y\n'
  [ "$status" -eq 1 ]
  [[ "$output" == *"control characters"* && "$output" == *"not approved"* ]]
  [ ! -d "$CFG/trust" ] || [ -z "$(ls -A "$CFG/trust")" ]
  trust "$PROJ" # even a hash recorded by other means does not get such a file honoured
  run_engine -- asb claude --version
  [ "$status" -eq 1 ] && [ ! -s "$H/argv" ]
  printf '[allow]\npypi.org\r\r\n' >"$PROJ/.agent-sandbox" # a carriage return counts, but one directly before the newline (#534)
  run_trust 'y\n'
  [ "$status" -eq 1 ] && [[ "$output" == *"control characters"* ]]
  printf '[allow]\npypi.org   # n\303\244ide\n' >"$PROJ/.agent-sandbox" # UTF-8 in a comment: shown as it is, accepted
  local l w
  engine_cmd
  # as the terminal's locale has it: in none, or C, a terminal takes the bytes one by one; whichever verb asks
  for w in --trust "--apply [allow] pypi.org"; do
    for l in LC_ALL=C LANG=C USER=t LC_ALL=C.UTF-8 LANG=C.UTF-8; do
      # shellcheck disable=SC2086 # the words, split
      run bash -c 'cd "$1" && printf "n\n" | env -i HOME="$2" PATH="$3" "$4" "${@:5}" 2>&1' _ "$PROJ" "$H/home" "$H/bin:/usr/bin:/bin" "$l" "${ENGINE_CMD[@]}" $w
      if [[ "$l" == *UTF-8 ]]; then [[ "$output" == *$'n\303\244ide'* ]]; else [[ "$output" == *'nM-CM-$'* && "$output" != *$'\303'* ]]; fi || return 1
    done
  done
  run_trust 'y\n'
  [ "$status" -eq 0 ]
  [[ "$output" == *"approved."* ]]
  run_engine -- asb claude --version
  [ "$status" -eq 0 ] && [[ "$output" == *"session allowlist: pypi.org"* ]]
}

@test "a NUL byte is a control character: --trust refuses the file, a launch refuses it, and a purpose file with one at both" {
  printf 'A.\n' >"$PROJ/purpose.md"
  # inside [briefing]'s name: bash's read drops the NUL, so the parser reads [briefing]
  printf '[brie\0fing]\nfile = purpose.md\n' >"$PROJ/.agent-sandbox"
  run_trust 'y\nn\n'
  [ "$status" -eq 1 ]
  [[ "$output" == *".agent-sandbox contains control characters"* && "$output" == *"not approved"* ]]
  [[ "$output" != *"null byte"* ]] # no bash warning from a substitution that dropped it
  [ -z "$(record_of)" ]
  mkdir -p "$CFG/trust" # even an approval recorded by other means does not get such a file honoured
  digest_of "$PROJ/purpose.md" >"$CFG/trust/$(printf '%s' "$PROJ" | sha256sum | cut -d' ' -f1)"
  run_engine -- asb claude --version
  [ "$status" -eq 1 ]
  [[ "$output" == *"control characters"* ]]
  [ ! -s "$H/argv" ]
  # a purpose file with one: refused by the review (#534), and by a launch
  rm -rf "$CFG/trust"
  printf '[briefing]\nfile = purpose.md\n' >"$PROJ/.agent-sandbox"
  printf 'A.\0hidden\n' >"$PROJ/purpose.md"
  run_trust 'y\nn\n'
  [ "$status" -eq 1 ]
  [[ "$output" == *"purpose file $PROJ/purpose.md contains control characters"* && "$output" == *"not approved"* ]]
  [ -z "$(record_of)" ]
  mkdir -p "$CFG/trust" # an approval recorded by other means
  digest_of "$PROJ/purpose.md" >"$CFG/trust/$(printf '%s' "$PROJ" | sha256sum | cut -d' ' -f1)"
  run_engine -- asb claude --version
  [ "$status" -eq 1 ]
  [[ "$output" == *"purpose file $PROJ/purpose.md contains control characters"* ]]
  [ ! -s "$H/argv" ]
}

# The approval record's files and their sha256, to compare before and after a review.
trust_sums() { (cd "$CFG/trust" && find . -type f -print0 | sort -z | xargs -0 sha256sum); }

# A link a launch found and could not ask about, pending for the review (#401): $PROJ/x
# to $H/ext, read-write.
pending_link() {
  mkdir -p "$H/ext" "$CFG/trust"
  ln -s "$H/ext" "$PROJ/x"
  printf '%s\t%s\t%s\t%s\t%s\n' "$PROJ/x" "$PROJ/x -> $H/ext" "$H/ext" dir read-write \
    >"$CFG/trust/$(printf '%s' "$PROJ" | sha256sum | cut -d' ' -f1).links.pending.r"
}

@test "--trust --yes approves the file and no link: the one that waits is named, and nothing is read; a file that is gone is forgotten" {
  pending_link
  local rec
  rec="$CFG/trust/$(printf '%s' "$PROJ" | sha256sum | cut -d' ' -f1)"
  printf '[allow]\npypi.org\n' >"$PROJ/.agent-sandbox"
  run_engine -- asb --trust --yes </dev/null
  [ "$status" -eq 0 ]
  [[ "$output" == *"[y/N] yes (--yes)"*"approved."*"x = read-write outside:"*"1 implied declaration(s) not approved: --yes answers for .agent-sandbox alone; asb --trust asks about each" ]]
  [[ "$output" != *"approve this link"* ]]
  [ -f "$rec" ] && [ ! -e "$rec.links" ]
  run_engine -- asb claude --version
  [ "$status" -eq 0 ] && [[ "$output" == *"session allowlist: pypi.org"* ]]
  rm "$PROJ/.agent-sandbox"
  run_engine -- asb --yes --trust </dev/null
  [ "$status" -eq 0 ]
  [[ "$output" == *"approval forgotten"* ]]
  [ ! -e "$rec" ] && [ ! -e "$rec.links" ]
  printf '[allow]\npypi.org\033\n' >"$PROJ/.agent-sandbox"
  run_engine -- asb --trust --yes </dev/null
  [ "$status" -eq 1 ]
  [[ "$output" == *"control characters"*"not approved"* ]]
  [ ! -e "$rec" ] && [ ! -e "$rec.links" ]
}

@test "printf y | asb --trust approves no link: with no terminal the first line is the file's, asked about or not; the next is the link's" {
  pending_link
  local lrec
  lrec="$CFG/trust/$(printf '%s' "$PROJ" | sha256sum | cut -d' ' -f1).links"
  printf '[allow]\npypi.org\n' >"$PROJ/.agent-sandbox"
  local said
  for said in "agent-sandbox: approved." "this exact content is already approved."; do
    run_trust 'y\n'
    [ "$status" -eq 0 ]
    [[ "$output" == *"$said"* ]]
    [[ "$output" == *"approve this link for $PROJ? [y/N] " ]]
    [ ! -e "$lrec" ]
  done
  run_trust 'y\ny\n'
  [ "$status" -eq 0 ] && [ -s "$lrec" ]
}

@test "a review that breaks may have read no line, so it asks about no link: Python's 1, any other status, a kill" {
  pending_link
  local lrec how
  lrec="$CFG/trust/$(printf '%s' "$PROJ" | sha256sum | cut -d' ' -f1).links"
  printf '[allow]\npypi.org\n' >"$PROJ/.agent-sandbox"
  for how in 'exit 1' 'exit 2' 'exit 127' 'kill -9 $$' 'shift 3; set -- -c "raise MemoryError"'; do
    # shellcheck disable=SC2016 # the stub's own
    printf '#!/bin/bash\n[[ "$2" != review ]] || { %s; }\nexec %q -I -S "$@"\n' "$how" "$H/home/.local/share/agent-sandbox/python-env/current/env/bin/python3" >"$H/py-stub"
    chmod +x "$H/py-stub"
    AGENT_SANDBOX_TEST_PYTHON="$H/py-stub" run_trust 'y\ny\n'
    [ "$status" -eq 1 ]
    [[ "$output" != *"approve this link"* ]]
    [ ! -e "$lrec" ] && [ -z "$(record_of)" ]
  done
  # a review that ends with its own 1 is not one that broke
  printf '[allow]\npypi.org\033\n' >"$PROJ/.agent-sandbox"
  run_trust 'y\nn\n'
  [ "$status" -eq 1 ]
  [[ "$output" == *"control characters"*"approve this link for $PROJ? [y/N] " ]]
  [ ! -e "$lrec" ]
}

# the trust record of $PROJ: none, or not what the file is now
record_of() { cat -- "$CFG/trust/$(printf '%s' "$PROJ" | sha256sum | cut -d' ' -f1)" 2>/dev/null; }

# edited -- the file edited by someone else while its review waits: a host appended
edited() { printf '[allow]\nevil.example\n' >>"$PROJ/.agent-sandbox"; }

@test "--trust: a file edited between the review and the yes is not approved; the yes records nothing, and the edit stands (T69)" {
  printf '[allow]\npypi.org\n' >"$PROJ/.agent-sandbox"
  trust_racing edited
  [ "$status" -eq 1 ]
  [[ "$output" == *"$PROJ/.agent-sandbox changed after its review began (by you, by the agent, or by a pull), so this yes is not recorded; review it again: "*"--trust"* ]]
  [[ "$output" == *"not approved; launches from here refuse until it is."* ]]
  [[ "$output" != *"approved."* ]]
  [ -z "$(record_of)" ]
  [ "$(cat "$PROJ/.agent-sandbox")" = "$(printf '[allow]\npypi.org\n[allow]\nevil.example')" ]
  run_engine -- asb claude --version
  [ "$status" -eq 1 ]
  [[ "$output" == *"has never been approved"* ]]
}

# T70: a yes approves the purpose files the review showed. purpose_a -- a dot-file that
# briefs every role from purpose.md, which says A
purpose_a() {
  printf 'A, the purpose reviewed.\n' >"$PROJ/purpose.md"
  printf '[allow]\npypi.org\n[briefing]\nfile = purpose.md\n' >"$PROJ/.agent-sandbox"
}
# the digest a launch computes for the dot-file and the purpose files given, in that order
digest_of() {
  local f
  {
    sha256sum <"$PROJ/.agent-sandbox" | cut -d' ' -f1
    for f in "$@"; do printf '%s %s\n' "$(sha256sum <"$f" | cut -d' ' -f1)" "$f"; done
  } | sha256sum | cut -d' ' -f1
}

# trust_signalled SIG -- --trust in a process group of its own, as a terminal's job, with
# SIGINT at its default (a background job's is ignored); once it asks, SIG to the whole
# group, as a terminal sends ^C or a hang-up. Its exit status into $status.
trust_signalled() {
  engine_cmd
  rm -f "$H/answers"
  mkfifo "$H/answers"
  (
    cd "$PROJ" || exit 99
    exec setsid env --default-signal=INT -i HOME="$H/home" PATH="$H/bin:/usr/bin:/bin" USER=tester \
      AGENT_SANDBOX_SESSION_BASE="$H/base" "${ENGINE_CMD[@]}" --profile claude --trust \
      <"$H/answers" >"$H/trust.out" 2>&1
  ) &
  local pid=$! fd
  exec {fd}>"$H/answers"
  wait_until grep -q 'approve this .agent-sandbox' "$H/trust.out"
  kill -s "$1" -- "-$pid"
  exec {fd}>&- # an end of input too: a handler that does not end it cannot hang the test
  status=0
  wait "$pid" || status=$?
}

@test "--trust: a ^C, a TERM or a hang-up while it asks changes nothing, and ends as the signal does (T70)" {
  [[ -z "${AGENT_SANDBOX_KCOV:-}" ]] || skip "kcov, in the group, takes the signal itself, and exits 255"
  purpose_a
  local s
  for s in INT:130 TERM:143 HUP:129; do
    trust_signalled "${s%:*}"
    [ "$status" -eq "${s#*:}" ]
    [ -z "$(record_of)" ]
  done
}

@test "--trust: the file approved, then a link declined: the file's approved. stands, and nothing more is said (#484)" {
  pending_link
  printf '[allow]\npypi.org\n' >"$PROJ/.agent-sandbox"
  run_trust 'y\nn\n'
  [ "$status" -eq 0 ]
  [[ "$output" == *"approve this .agent-sandbox for $PROJ? [y/N] agent-sandbox: approved."* ]]
  [[ "$output" != *"launches from here refuse"* ]]
  [[ "$output" != *"stays approved"* ]]
  [[ "$output" == *"approve this link for $PROJ? [y/N] " ]] # the declined link is the last word
  [ ! -e "$CFG/trust/$(printf '%s' "$PROJ" | sha256sum | cut -d' ' -f1).links" ]
  run_engine -- asb claude --version
  [ "$status" -eq 0 ]
}

@test "--trust: the file approved, then a link's record cannot be written: that is said with its path, no line says the file is unapproved, exit 1 (#484, #487)" {
  pending_link
  local lrec
  lrec="$CFG/trust/$(printf '%s' "$PROJ" | sha256sum | cut -d' ' -f1).links"
  mkdir "$lrec.lock" # the record's lock cannot be opened
  printf '[allow]\npypi.org\n' >"$PROJ/.agent-sandbox"
  run_trust 'y\ny\n'
  [ "$status" -eq 1 ]
  [[ "$output" == *"approve this .agent-sandbox for $PROJ? [y/N] agent-sandbox: approved."* ]]
  [[ "$output" == *"approve this link for $PROJ? [y/N] agent-sandbox: the link's record could not be written to $lrec.lock; the file's approval stands, and the link stays unapproved (asked again at the next review)." ]] # the last word
  [[ "$output" != *"not approved"* ]]
  # no raw error
  [[ "$output" != *"Is a directory"* ]]
  [ ! -e "$lrec" ]
  cmp -s "$PROJ/.agent-sandbox" "$CFG/trust/$(printf '%s' "$PROJ" | sha256sum | cut -d' ' -f1).approved"
  run_engine -- asb claude --version
  [ "$status" -eq 0 ]
  [[ "$output" == *"session allowlist: pypi.org"* ]]
  # not recorded, so the next review asks about the link again
  rmdir "$lrec.lock"
  run_trust 'y\ny\n'
  [ "$status" -eq 0 ]
  [[ "$output" == *"approve this link for $PROJ? [y/N] agent-sandbox: approved."* ]]
  [ -s "$lrec" ]
}

@test "--trust: a file approved as it is, not asked about, then a link's record cannot be written: the file's approval stands, exit 1 (#484, T104)" {
  pending_link
  printf '[allow]\npypi.org\n' >"$PROJ/.agent-sandbox"
  run_trust 'y\nn\n'
  [ "$status" -eq 0 ]
  mkdir "$CFG/trust/$(printf '%s' "$PROJ" | sha256sum | cut -d' ' -f1).links.lock" # the record's lock cannot be opened
  local before
  before="$(trust_sums)"
  run_trust 'y\ny\n' # the first line is the file's, not asked about
  [ "$status" -eq 1 ]
  [[ "$output" == *"this exact content is already approved."* && "$output" != *"approve this .agent-sandbox"* ]]
  [[ "$output" == *"agent-sandbox: the link's record could not be written to "*".links.lock; the file's approval stands, and the link stays unapproved (asked again at the next review)." ]] # the last word
  [[ "$output" != *"not approved"* ]]
  [[ "$output" != *"launches from here refuse"* ]]
  [ "$(trust_sums)" = "$before" ]
}

@test "--trust: the file's approval cannot be written: that is said with its path, not approved, exit 1 (#487)" {
  printf '[allow]\npypi.org\n' >"$PROJ/.agent-sandbox"
  local rec
  rec="$CFG/trust/$(printf '%s' "$PROJ" | sha256sum | cut -d' ' -f1)"
  mkdir -p "$rec" # the digest cannot be written
  run_trust 'y\n'
  [ "$status" -eq 1 ]
  [[ "$output" == *"approve this .agent-sandbox for $PROJ? [y/N] agent-sandbox: the approval could not be written to $rec: not approved."* ]]
  [[ "$output" == *"agent-sandbox: not approved; launches from here refuse until it is." ]] # the last word
  # no raw error
  [[ "$output" != *"Is a directory"* ]]
  [[ "$output" != *"agent-sandbox: approved."* ]]
  run_engine -- asb claude --version
  [ "$status" -eq 1 ]
  [ ! -s "$H/argv" ]
}

@test "--trust: the file declined, then a link's record cannot be written: no line says the file's approval stands, not approved, exit 1 (#487)" {
  pending_link
  local lrec
  lrec="$CFG/trust/$(printf '%s' "$PROJ" | sha256sum | cut -d' ' -f1).links"
  mkdir "$lrec.lock"
  printf '[allow]\npypi.org\n' >"$PROJ/.agent-sandbox"
  run_trust 'n\ny\n'
  [ "$status" -eq 1 ]
  # the file's part whole, its last line too, then the link's
  [[ "$output" == *"agent-sandbox: not approved; launches from here refuse until it is."$'\n'*"approve this link for $PROJ? [y/N] agent-sandbox: the link's record could not be written to $lrec.lock; the link stays unapproved (asked again at the next review)." ]]
  [[ "$output" != *"approval stands"* ]]
}

@test "--trust: no .agent-sandbox, and a link's record cannot be written: that is said with its path, and nothing of a file, exit 1 (#487)" {
  pending_link
  local lrec
  lrec="$CFG/trust/$(printf '%s' "$PROJ" | sha256sum | cut -d' ' -f1).links"
  mkdir "$lrec.lock"
  run_trust 'y\n'
  [ "$status" -eq 1 ]
  [[ "$output" == *"approve this link for $PROJ? [y/N] agent-sandbox: the link's record could not be written to $lrec.lock; the link stays unapproved (asked again at the next review)." ]] # the last word
  [[ "$output" != *"approval stands"* ]]
  [[ "$output" != *"not approved"* && "$output" != *"no .agent-sandbox in"* ]] # there was a link to review
}

@test "--trust: no .agent-sandbox, and the link record itself cannot be written: that is said with its path, exit 1 (#487)" {
  pending_link
  local lrec
  lrec="$CFG/trust/$(printf '%s' "$PROJ" | sha256sum | cut -d' ' -f1).links"
  : >"$lrec.lock" # the lock opens; the store takes no new file
  chmod 555 "$CFG/trust"
  run_trust 'y\n'
  chmod 755 "$CFG/trust"
  [ "$status" -eq 1 ]
  [[ "$output" == *"approve this link for $PROJ? [y/N] agent-sandbox: the link's record could not be written to $lrec; the link stays unapproved (asked again at the next review)." ]] # the last word
  # no raw error
  [[ "$output" != *"Permission denied"* ]]
  [ ! -e "$lrec" ]
}

@test "--trust: no .agent-sandbox, and a directory where the link record would be: that is said with its path, exit 1, no temporary left, and nothing moved into it (#487)" {
  pending_link
  local lrec
  lrec="$CFG/trust/$(printf '%s' "$PROJ" | sha256sum | cut -d' ' -f1).links"
  mkdir "$lrec"
  run_trust 'y\n'
  [ "$status" -eq 1 ]
  [[ "$output" == *"approve this link for $PROJ? [y/N] agent-sandbox: the link's record could not be written to $lrec; the link stays unapproved (asked again at the next review)." ]] # the last word
  [[ "$output" != *"approved."* ]]
  # no raw error
  [[ "$output" != *"cannot overwrite"* ]]
  [ -z "$(ls -A "$lrec")" ]
  [ -z "$(find "$CFG/trust" -name '*.tmp')" ]
}

@test "a launch at a terminal: a link it needs, answered yes, and its record cannot be written: said with its path, then the launch refuses, saying so (#487)" {
  command -v script >/dev/null || skip "script(1) is not on PATH: no terminal to test the review on"
  mkdir -p "$H/ext/b" "$CFG/trust"
  touch "$H/ext/b/f.md"
  ln -s "$H/ext" "$PROJ/lnk"
  local lrec
  lrec="$CFG/trust/$(printf '%s' "$PROJ" | sha256sum | cut -d' ' -f1).links"
  mkdir "$lrec.lock" # the record's lock cannot be opened
  run_engine_tty 'y\n' AGENT_SANDBOX_NET=none -- asb --connect './lnk/b/f.md = read-only' claude --version
  [ "$status" -eq 1 ]
  [[ "$output" == *"approve this link for $PROJ? [y/N] agent-sandbox: the link's record could not be written to $lrec.lock; the link stays unapproved (asked again at the next review)."* ]]
  [[ "$output" == *"agent-sandbox: not approved; refusing to launch."* ]]
  [ ! -s "$H/argv" ]
}

@test "--apply creates a missing file with the section and the line, then runs --trust's review" {
  run_apply 'y\n' '[allow]' pypi.org
  [ "$status" -eq 0 ]
  [[ "$output" == *"added to [allow]: pypi.org"* && "$output" == *"created $PROJ/.agent-sandbox"* ]]
  [ "$(cat "$PROJ/.agent-sandbox")" = $'[allow]\npypi.org' ]
  [[ "$output" == *"approve this .agent-sandbox"*"approved."* ]]
  [[ "$output" == *"the change applies at the next launch of every role"* ]]
  [ ! -s "$H/argv" ] # bwrap never ran
  [ -f "$CFG/trust/$(printf '%s' "$PROJ" | sha256sum | cut -d' ' -f1)" ]
  run_engine -- asb claude --version
  [ "$status" -eq 0 ]
  [[ "$output" == *"session allowlist: pypi.org"* ]]
}

@test "--apply a second time adds nothing and, approved as it stands, asks nothing" {
  run_apply 'y\n' '[allow]' pypi.org
  [ "$status" -eq 0 ]
  local before
  before="$(cat "$PROJ/.agent-sandbox")"
  run_apply - '[allow]' '  pypi.org  # again'
  [ "$status" -eq 0 ]
  [[ "$output" == *"already in [allow]: pypi.org"* && "$output" == *"nothing to add"* ]]
  [[ "$output" == *"already approved"* && "$output" != *"approve this"* ]]
  [ "$(cat "$PROJ/.agent-sandbox")" = "$before" ]
}

@test "--apply declined keeps the edit in the file, unapproved, and says so" {
  printf '[allow]\npypi.org\n' >"$PROJ/.agent-sandbox"
  run_trust 'y\n'
  run_apply 'n\n' '[allow]' github.com
  [ "$status" -eq 0 ]
  [[ "$output" == *"not approved"* && "$output" == *"stays in .agent-sandbox, unapproved"* ]]
  grep -qx github.com "$PROJ/.agent-sandbox"
  run_engine -- asb claude --version
  [ "$status" -eq 1 ] && [ ! -s "$H/argv" ]
  run_apply 'n\n' '[allow]' github.com # nothing to add, and still asked
  [[ "$output" == *"nothing to add"*"approve this"*"not approved"* && "$output" != *"already approved"* ]]
}

@test "--apply asks about a link that waits after the file, on the same input, and then says what became of the change (T104)" {
  pending_link
  run_apply 'n\ny\n' '[allow]' pypi.org # each answer its own question's
  [ "$status" -eq 0 ]
  [[ "$output" == *"approve this .agent-sandbox for $PROJ? [y/N] agent-sandbox: not approved;"*"approve this link for $PROJ? [y/N] agent-sandbox: approved."$'\n'"agent-sandbox: the change stays in .agent-sandbox, unapproved"* ]]
  run_apply 'y\n' '[allow]' github.com
  [ "$status" -eq 0 ]
  [[ "$output" != *"approve this link"* && "$output" == *"agent-sandbox: approved."$'\n'"agent-sandbox: the change applies at the next launch of every role." ]]
}

@test "--apply on a link whose record cannot be written: 1, and the file's approval and what follows it stand (T104)" {
  pending_link
  mkdir "$CFG/trust/$(printf '%s' "$PROJ" | sha256sum | cut -d' ' -f1).links.lock"
  run_apply 'y\ny\n' '[allow]' pypi.org
  [ "$status" -eq 1 ]
  [[ "$output" == *"the file's approval stands, and the link stays unapproved"*$'\n'"agent-sandbox: the change applies at the next launch of every role." ]]
}

@test "--apply warns at a file's first role section, and goes on to the review" {
  printf '[allow]\npypi.org\n' >"$PROJ/.agent-sandbox"
  run_apply 'y\n' '[allow:gh-setup]' x.org
  [ "$status" -eq 0 ]
  [[ "$output" == *"warning — [allow:gh-setup] is this file's first role section"*"[connect:*]"* ]]
  [[ "$output" == *"approved."* && "$output" == *"the roles matching 'gh-setup'"* ]]
  run_apply 'y\n' '[allow:gh-*]' y.org # a second role section is not the first
  [ "$status" -eq 0 ]
  [[ "$output" != *"first role section"* ]]
}

@test "--apply adds a [permissions:ROLE] rule, and the review names it" {
  printf '[connect:gate]\n' >"$PROJ/.agent-sandbox"
  run_apply 'y\n' '[permissions:gate]' 'Bash(git push:*)'
  [ "$status" -eq 0 ]
  [[ "$output" == *"[permissions:gate] Bash(git push:*): a permission rule the agent gets without asking you, for the roles gate"* ]]
  [[ "$output" == *"approved."* ]]
  grep -A1 -xF '[permissions:gate]' "$PROJ/.agent-sandbox" | grep -qxF 'Bash(git push:*)'
}

@test "--apply refuses an unknown section, a suffix the section does not take, and fewer than two words" {
  run_apply - '[bogus]' x
  [ "$status" -eq 2 ]
  [[ "$output" == *"[bogus] is not a section of .agent-sandbox"*"[connect]"*"[allow]"*"[claude]"* ]]
  run_apply - '[seccomp:r]' 'mode = off'
  [ "$status" -eq 2 ]
  [[ "$output" == *"does not take a role suffix"* ]]
  run_apply - allow x
  [ "$status" -eq 2 ]
  [[ "$output" == *"not a section header"* ]]
  run_apply - '[allow]'
  [ "$status" -eq 2 ]
  [[ "$output" == *"--apply needs a section and a line"* ]]
  [ ! -e "$PROJ/.agent-sandbox" ]
}

@test "--apply runs on the host: inside a sandbox it is refused, and the file is untouched" {
  # Inside is pid 1 being bubblewrap (_as_inside_sandbox), which a unit test cannot
  # arrange; the engine is sourced and that one test answered yes.
  # shellcheck disable=SC2016 # expanded by the inner bash
  run env -i HOME="$H/home" PATH="$H/bin:/usr/bin:/bin" bash -c '
    cd "$1" && source "$2" && _as_inside_sandbox() { return 0; } && agent_sandbox --apply "[allow]" x.org
  ' _ "$PROJ" "$ENGINE" </dev/null
  [ "$status" -eq 2 ]
  [[ "$output" == "agent-sandbox: inside a sandbox asb runs a command as it is, "* && "${#lines[@]}" -eq 1 ]]
  [ ! -e "$PROJ/.agent-sandbox" ]
}

@test "--apply that cannot write the file fails and leaves no temp behind" {
  [ "$(id -u)" -ne 0 ] || skip "root writes a file of mode 444"
  printf '[allow]\npypi.org\n' >"$PROJ/.agent-sandbox"
  chmod 444 "$PROJ/.agent-sandbox" # the file is written in place (#389): its mode is what refuses
  run_apply - '[allow]' github.com
  chmod 644 "$PROJ/.agent-sandbox"
  [ "$status" -ne 0 ]
  [[ "$output" == *"agent-sandbox: $PROJ/.agent-sandbox could not be written: Permission denied; nothing was written"* ]]
  [[ "$output" != *"added to [allow]"* ]] # said only once the file has it
  [[ "$output" != *"approve this"* ]]     # and no review of a file it did not write
  [ "$(cat "$PROJ/.agent-sandbox")" = $'[allow]\npypi.org' ]
  [ -z "$(find "$PROJ" -maxdepth 1 -name '.agent-sandbox.?*')" ]
  # a new file in a directory that refuses it: nothing made, no temp
  rm "$PROJ/.agent-sandbox"
  chmod 555 "$PROJ"
  run_apply - '[allow]' github.com
  chmod 755 "$PROJ"
  [ "$status" -ne 0 ]
  [ ! -e "$PROJ/.agent-sandbox" ]
  [ -z "$(find "$PROJ" -maxdepth 1 -name '.agent-sandbox.?*')" ]
}

@test "_as_dotfile_write: an existing file in place, cut to the new text; a new file made; a link replaced, its target untouched (#389)" {
  source_engine
  local d="$H/wr" ino
  mkdir -p "$d"
  printf 'a much longer old text\nwith two lines\n' >"$d/.agent-sandbox"
  ino="$(stat -c %i "$d/.agent-sandbox")"
  printf 'new\n' | _as_dotfile_write "$d/.agent-sandbox"
  [ "$(stat -c %i "$d/.agent-sandbox")" = "$ino" ]
  [ "$(od -An -c "$d/.agent-sandbox" | tr -d ' ')" = 'new\n' ] # no tail of the old text
  printf 'grown to a longer text\n' | _as_dotfile_write "$d/.agent-sandbox"
  [ "$(stat -c %i "$d/.agent-sandbox")" = "$ino" ]
  [ "$(cat "$d/.agent-sandbox")" = 'grown to a longer text' ]
  printf 'fresh\n' | _as_dotfile_write "$d/new"
  [ "$(cat "$d/new")" = fresh ]
  [ "$(stat -c %a "$d/new")" = "$(printf '%o' $((0666 & ~0$(umask))))" ]
  printf 'KEEP\n' >"$d/target"
  ln -s "$d/target" "$d/link"
  printf 'policy\n' | _as_dotfile_write "$d/link"
  [ "$(cat "$d/target")" = KEEP ]
  [ ! -L "$d/link" ]
  [ "$(cat "$d/link")" = policy ]
  [ -z "$(find "$d" -name '.agent-sandbox.?*')" ]
}

@test "_as_dotfile_write: a write that fails once begun says the file may be half-written and keeps the intended text in a file it names; a file swapped for a link after the check is not written through (#389)" {
  source_engine
  local d="$H/w f" t # a space in the path: the recovery command quotes it
  mkdir -p "$d"
  printf 'old text\n' >"$d/.agent-sandbox"
  # shellcheck disable=SC2329 # called by _as_dotfile_write, not here
  truncate() { return 1; } # the cut fails after the text is written
  run _as_dotfile_write "$d/.agent-sandbox" < <(printf 'new\n')
  unset -f truncate
  [ "$status" -eq 1 ]
  [[ "$output" == *"agent-sandbox: $d/.agent-sandbox could not be written in full, and may be half-written now. The text it was to have is kept in "* ]]
  t="${output#*is kept in }" t="${t%%: put it*}"
  [ "$(cat "$t")" = new ]
  # the command it prints, run as printed, puts the text in place
  local cmd="${output#*put it in place with  }"
  cmd="${cmd%%  (or restore*}"
  bash -c "$cmd"
  [ "$(cat "$d/.agent-sandbox")" = new ]
  rm -f "$t"
  # shellcheck disable=SC2329 # called by _as_dotfile_write, not here
  dd() { return 1; } # the write itself fails
  run _as_dotfile_write "$d/.agent-sandbox" < <(printf 'other\n')
  unset -f dd
  [ "$status" -eq 1 ]
  [[ "$output" == *"may be half-written now"* ]]
  t="${output#*is kept in }" t="${t%%: put it*}"
  [ "$(cat "$t")" = other ]
  rm -f "$t"
  # a link put at the file between the check and the open: its target is never written
  printf 'old\n' >"$d/.agent-sandbox"
  printf 'KEEP\n' >"$d/target"
  # shellcheck disable=SC2329 # called by _as_dotfile_write, not here
  # (its second mktemp: the first is _as_dotfile_write's private copy of the text, #534;
  # each runs in a command substitution, so the count is kept in a file)
  mktemp() {
    printf x >>"$H/mktemp.calls"
    if [[ "$(cat "$H/mktemp.calls")" == xx ]]; then rm -f "$d/.agent-sandbox" && ln -s "$d/target" "$d/.agent-sandbox"; fi
    command mktemp "$@"
  }
  rm -f "$H/mktemp.calls"
  run _as_dotfile_write "$d/.agent-sandbox" < <(printf 'evil\n')
  unset -f mktemp
  [ "$status" -eq 1 ]
  [[ "$output" == *"$d/.agent-sandbox became a symbolic link or another file while it was written; nothing was written"* ]]
  [ "$(cat "$d/target")" = KEEP ]
  # ...and one put back as a regular file right after the open, so the path is no link
  # when it is looked at again: the descriptor is not the file's, and nothing is written
  rm -f "$d/.agent-sandbox"
  printf 'old\n' >"$d/.agent-sandbox"
  # shellcheck disable=SC2329 # called by _as_dotfile_write, not here
  # (its second mktemp: the first is _as_dotfile_write's private copy of the text, #534;
  # each runs in a command substitution, so the count is kept in a file)
  mktemp() {
    printf x >>"$H/mktemp.calls"
    if [[ "$(cat "$H/mktemp.calls")" == xx ]]; then rm -f "$d/.agent-sandbox" && ln -s "$d/target" "$d/.agent-sandbox"; fi
    command mktemp "$@"
  }
  rm -f "$H/mktemp.calls"
  # shellcheck disable=SC2329 # called by _as_dotfile_write, not here
  stat() {
    local r
    r="$(command stat "$@")"
    if [[ -L "$d/.agent-sandbox" ]]; then rm -f "$d/.agent-sandbox" && printf 'back\n' >"$d/.agent-sandbox"; fi
    printf '%s\n' "$r"
  }
  run _as_dotfile_write "$d/.agent-sandbox" < <(printf 'evil\n')
  unset -f mktemp stat
  [ "$status" -eq 1 ]
  [[ "$output" == *"became a symbolic link or another file while it was written; nothing was written"* ]]
  [ "$(cat "$d/target")" = KEEP ]
  [ "$(cat "$d/.agent-sandbox")" = back ]
}

@test "memory scoping uses Claude Code's slug scheme, so a project path with a dot still finds its own state" {
  # The bats temp paths have no dots, so the plain "/"-only rule passed for years
  # while being wrong. A project directory with characters Claude Code converts
  # is the case that matters: get the slug wrong and the engine binds a directory
  # that does not exist, leaving the project's own memory and transcripts hidden.
  local proj="$H/proj.x+y"
  mkdir -p "$proj"
  printf '[share-memory]\n' >"$proj/.agent-sandbox"
  trust "$proj"
  local real s wrong
  real="$(cd "$proj" && pwd -P)"
  s="$(slug "$real")"
  [[ "$s" != *.* && "$s" != *+* ]] # the slug itself converts . and +
  [[ "$s" == *"-proj-x-y" ]]
  wrong="${real//\//-}" # what the old "/"-only rule produced
  [[ "$wrong" == *.* ]] # and that one still carries the dot
  RUN_CWD="$proj" run_engine -- asb claude --version
  [ "$status" -eq 0 ]
  local sbox="$H/home/.local/state/agent-sandbox/claude/${real//[^A-Za-z0-9-]/-}/default"
  argv_has --bind "$(projects_own "$sbox")" "$C/projects"
  argv_has --bind "$C/projects/$s/memory" "$C/projects/$s/memory" # the channel's path is this slug's
  run ! grep -qF "$C/projects/$wrong" "$H/argv"
}

@test "--check prints the GPU nodes a launch binds, and the [gpu] devices list as written with its source (#335)" {
  printf '[gpu]\ndevices = /dev/null /dev/nvidia-absent-335\n[gpu:impl]\ndevices = /dev/zero\n[gpu:default]\nmode = on\n' >"$PROJ/.agent-sandbox"
  trust "$PROJ"
  engine_cmd
  run bash -c 'cd "$1" && env -i HOME="$2" PATH="$3" "${@:4}" --check 2>&1 </dev/null' _ "$PROJ" "$H/home" "$H/bin:/usr/bin:/bin" "${ENGINE_CMD[@]}"
  [ "$status" -eq 0 ]
  [[ "$output" == *$'\n  gpu: on -- /dev/null\n  gpu devices: /dev/null /dev/nvidia-absent-335 -- [gpu] devices\n'* ]]
  run bash -c 'cd "$1" && env -i HOME="$2" PATH="$3" "${@:4}" --check --role impl 2>&1 </dev/null' _ "$PROJ" "$H/home" "$H/bin:/usr/bin:/bin" "${ENGINE_CMD[@]}"
  [ "$status" -eq 0 ]
  [[ "$output" == *$'\n  gpu: on -- /dev/zero\n  gpu devices: /dev/zero -- [gpu:impl] devices\n'* ]]
  run bash -c 'cd "$1" && env -i HOME="$2" PATH="$3" AGENT_SANDBOX_GPU_DEVICES=/dev/full "${@:4}" --check 2>&1 </dev/null' _ "$PROJ" "$H/home" "$H/bin:/usr/bin:/bin" "${ENGINE_CMD[@]}"
  [ "$status" -eq 0 ]
  [[ "$output" == *$'\n  gpu: on -- /dev/full\n  gpu devices: /dev/full -- AGENT_SANDBOX_GPU_DEVICES\n'* ]]
}

@test "a role glob with an extended pattern refuses the file by its line: at a launch, --check, --trust and --apply; --shutdown goes on without it, and --list reads none" {
  engine_cmd
  approve() { bash -c 'cd "$1" && printf "y\n" | env -i HOME="$2" PATH="$3" "${@:4}" --trust 2>&1' _ "$PROJ" "$H/home" "$H/bin:/usr/bin:/bin" "${ENGINE_CMD[@]}"; }
  local said="agent-sandbox: .agent-sandbox, line 3, section [deny:!(impl-*)]: the role glob '!(impl-*)' uses an extended pattern (@( ), !( ), +( ), ?( ) or *( )), which asb does not support: write it with *, ? and [...]"
  printf '[allow]\na.example\n[deny:impl-*]\nb.example\n' >"$PROJ/.agent-sandbox"
  run approve
  [ "$status" -eq 0 ]
  printf '[allow]\na.example\n[deny:!(impl-*)]\nb.example\n' >"$PROJ/.agent-sandbox"
  local w
  for w in "claude --version" "--role x claude" "--check claude" "--trust" "--apply [allow] c.example"; do
    # shellcheck disable=SC2086 # the words, split
    run_engine -- asb $w
    [ "$status" -eq 1 ]
    [[ "$output" == "$said" ]]
    [ ! -s "$H/argv" ]
  done
  [ "$(grep -c c.example "$PROJ/.agent-sandbox")" -eq 0 ]
  run_engine -- asb --profile claude --shutdown
  [[ "$output" == "$said"$'\n'*"no role of this project is running"* ]]
  run_engine -- asb --list
  [ "$output" = "asb --list: no role of this project has stores" ]
}

# ---- [agent] and [agent:<glob>] (#355) ----

@test "--apply '[agent:planner-1]' 'command = codex' writes the section and the review shows it (#355)" {
  printf '[connect:*]\n' >"$PROJ/.agent-sandbox"
  run_trust 'y\n'
  run_apply 'y\n' '[agent:planner-1]' 'command = codex'
  [ "$status" -eq 0 ]
  [ "$(cat "$PROJ/.agent-sandbox")" = $'[connect:*]\n\n[agent:planner-1]\ncommand = codex' ]
  [[ "$output" == *$'\n+[agent:planner-1]\n+command = codex\n'* ]]
  [[ "$output" == *"[agent:planner-1] command = codex: the agent of the roles planner-1 is codex"* ]]
  [[ "$output" == *"approved."* ]]
}

@test "--apply '[agent:planner-1]' 'account = work' writes the section and the review shows it (#355)" {
  printf '[connect:*]\n' >"$PROJ/.agent-sandbox"
  run_trust 'y\n'
  run_apply 'y\n' '[agent:planner-1]' 'account = work'
  [ "$status" -eq 0 ]
  [ "$(cat "$PROJ/.agent-sandbox")" = $'[connect:*]\n\n[agent:planner-1]\naccount = work' ]
  [[ "$output" == *"[agent:planner-1] account = work: the roles planner-1 run on the account 'work'"* ]]
  [[ "$output" == *"approved."* ]]
}

@test "--check lists the role's [agent] lines and a key set twice in one section (#355)" {
  printf '[agent]\ncommand = claude\n[agent:r*]\ncommand = codex\ncommand = claude -x\n[agent:q]\ncommand = other\n' >"$PROJ/.agent-sandbox"
  trust "$PROJ"
  run_engine -- asb --check --role r1
  [ "$status" -eq 0 ]
  [[ "$output" == *$'  agent: [agent] command = claude\n  agent: [agent:r*] command = codex\n  agent: [agent:r*] command = claude -x\n'* ]]
  [[ "$output" != *"agent: [agent:q]"* ]] # another role's
  [[ "$output" == *"[agent:r*] command: set twice; the earlier 'command = codex' never applies"* ]]
}

@test "a launch with no command runs the role's [agent:<glob>] command, its fixed arguments first; --resume after them (#355)" {
  printf '[agent:r]\ncommand = claude --model x\n' >"$PROJ/.agent-sandbox"
  trust "$PROJ"
  run_engine -- asb --role r
  [ "$status" -eq 0 ]
  [ "${JOINV[0]##*/}" = claude ]
  [ "${JOINV[*]:1}" = "--model x" ]
  run_engine -- asb --role r --resume
  [ "$status" -eq 0 ]
  [ "${JOINV[*]:1}" = "--model x --continue" ]
  # the record: where it was named, then its words; --status prints it
  local sb="$H/home/.local/state/agent-sandbox/claude/${PROJ//[^A-Za-z0-9-]/-}/r"
  [ "$(cat "$sb/agent")" = $'dotfile:[agent:r]\nclaude --model x' ]
  run_engine -- asb --role r --status
  [ "$status" -eq 0 ]
  [[ "$output" == *$'\n'"  agent: claude --model x -- .agent-sandbox [agent:r]"* ]]
  # a command typed on the line is the line's, the word alone
  run_engine -- asb --role r claude --model y
  [ "${JOINV[*]:1}" = "--model y" ]
  [ "$(cat "$sb/agent")" = $'line\nclaude' ]
}

@test "[agent:<glob>] effort: the profile's effort words (profile_effort_args) before the agent's own arguments, for that role and no other; before --resume's words; a typed command too" {
  printf '[connect:*]\n[agent:r]\ncommand = claude --model x\neffort = high\n' >"$PROJ/.agent-sandbox"
  trust "$PROJ"
  run_engine -- asb --role r
  [ "$status" -eq 0 ]
  [ "${JOINV[0]##*/}" = claude ]
  [ "${JOINV[*]:1}" = "--effort high --model x" ]
  run_engine -- asb --role r --resume
  [ "$status" -eq 0 ]
  [ "${JOINV[*]:1}" = "--effort high --model x --continue" ]
  # a command typed on the line: the role's level still, its own options not looked into;
  # one the user typed comes after the role's, so it is the one Claude Code takes
  run_engine -- asb --role r claude -p hi
  [ "$status" -eq 0 ]
  [ "${JOINV[*]:1}" = "--effort high -p hi" ]
  run_engine -- asb --role r claude --effort low -p hi
  [ "$status" -eq 0 ]
  [ "${JOINV[*]:1}" = "--effort high --effort low -p hi" ]
  # another role: none
  run_engine -- asb --role q claude -p hi
  [ "$status" -eq 0 ]
  [ "${JOINV[*]:1}" = "-p hi" ]
  # --exec runs a program, not the agent: nothing added
  run_engine -- asb --role r --profile claude --exec true x
  [ "$status" -eq 0 ]
  [ "${JOINV[*]}" = "true x" ]
}

@test "[agent] effort: a value that is not a level is refused at the review and by --check, naming the levels; a launch on a file approved with one refuses" {
  printf '[connect:*]\n[agent:r]\neffort = extreme\n' >"$PROJ/.agent-sandbox"
  run_trust 'y\n'
  [[ "$output" == *"[agent:r] effort = extreme: not an effort level -- one of low medium high xhigh max; a launch refuses it"* ]]
  [[ "$output" == *"a launch refuses this file as it is, so it cannot be approved."* ]]
  [ ! -f "$CFG/trust/$(printf '%s' "$PROJ" | sha256sum | cut -d' ' -f1)" ]
  run_engine -- asb --check --role r claude
  [ "$status" -ne 0 ]
  [[ "$output" == *"[agent:r] effort = extreme: not an effort level"* ]]
  # approved anyway (an engine that did not read the key approved it): the launch refuses
  trust "$PROJ"
  run_engine -- asb --role r claude
  [ "$status" -eq 2 ]
  [[ "$output" == *"role 'r': .agent-sandbox [agent:r] effort = extreme is not an effort level (low medium high xhigh max); refusing the launch"* ]]
  [ ! -s "$H/join" ]
  # another role does not take the line
  run_engine -- asb --role q claude
  [ "$status" -eq 0 ]
}

@test "the review and --check show a role's effort level and where it came from" {
  printf '[connect:*]\n[agent]\neffort = medium\n[agent:r1]\neffort = high\n[agent:r*]\neffort = low\n' >"$PROJ/.agent-sandbox"
  run_review
  [[ "$output" == *"[agent] effort = medium: every role run at the effort level medium, given to their agent by its profile (profile_effort_args) before the agent's own arguments"* ]]
  [[ "$output" == *"[agent:r1] effort = high: the roles r1 run at the effort level high"* ]]
  [[ "$output" == *"[agent:r1] effort = high: role r1 takes the later [agent:r*] effort = low instead"* ]]
  trust "$PROJ"
  run_engine -- asb --check --role q claude
  [ "$status" -eq 0 ]
  [[ "$output" == *"  effort: medium -- .agent-sandbox [agent]; given by profile claude (profile_effort_args) before the agent's arguments"* ]]
  run_engine -- asb --check --role r2 claude
  [[ "$output" == *"  effort: low -- .agent-sandbox [agent:r*]; given by profile claude (profile_effort_args) before the agent's arguments"* ]]
  [[ "$output" == *"  agent: [agent:r*] effort = low"* ]]
}

@test "[agent] effort and a typed subcommand or '--': the effort words go before them, so mcp list, mcp add's server command and auth status get theirs unchanged, on a launch and on a join" {
  printf '[connect:*]\n[agent]\ncommand = claude\neffort = medium\n' >"$PROJ/.agent-sandbox"
  trust "$PROJ"
  # a launch that starts the role
  run_engine -- asb claude mcp list
  [ "$status" -eq 0 ]
  [ "${JOINV[*]:1}" = "--effort medium mcp list" ]
  run_engine -- asb claude mcp add srv -- npx my-server
  [ "$status" -eq 0 ]
  [ "${JOINV[*]:1}" = "--effort medium mcp add srv -- npx my-server" ]
  run_engine -- asb --role r claude auth status
  [ "$status" -eq 0 ]
  [ "${JOINV[*]:1}" = "--effort medium auth status" ]
  # after the briefing's own words, in a slot of their own, once
  [ "${JOINB[0]}" = --settings ]
  [ "$(grep -n -x -m1 -- --settings "$H/join" | cut -d: -f1)" -lt "$(grep -n -x -m1 -- --effort "$H/join" | cut -d: -f1)" ]
  [ "$(grep -c -x -- --effort "$H/join")" -eq 1 ]
  # a join into the running role: the same
  engine_bg -- asb --role r claude
  run_engine -- asb --role r claude mcp add srv -- npx my-server
  [ "$status" -eq 0 ]
  [[ "$output" == *"joining role 'r'"* ]]
  [ "${JOINV[*]:1}" = "--effort medium mcp add srv -- npx my-server" ]
  [ "$(grep -c -x -- --effort "$H/join")" -eq 1 ]
  release_bg
}

@test "[agent] effort: profile_effort_args is called once for a launch, a typed command and a join, and never for --exec, a verb, a role verb, --check, effort = - or no level" {
  effort_hook_profiles
  printf '[connect:*]\n[agent]\ncommand = claude\neffort = high\n[agent:gate]\neffort = -\n' >"$PROJ/.agent-sandbox"
  trust "$PROJ"
  run_engine "$PE" -- asb --role r
  [ "$status" -eq 0 ]
  [ "$(effort_calls)" = high ]
  [ "${JOINV[*]:1}" = "--effort high" ]
  run_engine "$PE" -- asb --role r claude -p hi
  [ "$status" -eq 0 ]
  [ "$(effort_calls)" = high ]
  [ "${JOINV[*]:1}" = "--effort high -p hi" ]
  run_engine "$PE" -- asb --role r --profile claude --exec true x
  [ "$status" -eq 0 ]
  [ -z "$(effort_calls)" ]
  [ "${JOINV[*]}" = "true x" ]
  run_engine "$PE" -- asb --role r --check claude
  [ "$status" -eq 0 ]
  [ -z "$(effort_calls)" ]
  # effort = -: no level, no call
  run_engine "$PE" -- asb --role gate claude -p hi
  [ "$status" -eq 0 ]
  [ -z "$(effort_calls)" ]
  [ "${JOINV[*]:1}" = "-p hi" ]
  # a running role: its join gets the level; a verb (the profile's), --status and
  # --shutdown do not
  engine_bg "$PE" -- asb --role r claude
  effort_calls >/dev/null
  run_engine "$PE" -- asb --role r claude -p hi
  [ "$status" -eq 0 ]
  [[ "$output" == *"joining role 'r'"* ]]
  [ "$(effort_calls)" = high ]
  [ "${JOINV[*]:1}" = "--effort high -p hi" ]
  run_engine "$PE" -- asb --role r claude agents
  [ "$status" -eq 0 ]
  [ -z "$(effort_calls)" ]
  [ "${JOINV[*]:1}" = "agents" ]
  # the level is the project's file's as it is now, not as the role started: approved again with another, and changed without
  sed -i 's/high/low/' "$PROJ/.agent-sandbox"
  run_engine "$PE" -- asb --role r claude -p hi
  [ "$status" -eq 0 ]
  [ -z "$(effort_calls)" ]
  trust "$PROJ"
  run_engine "$PE" -- asb --role r claude -p hi
  [ "$status" -eq 0 ]
  [ "$(effort_calls)" = low ]
  run_engine "$PE" -- asb --role r --status
  [ -z "$(effort_calls)" ]
  run_engine "$PE" -- asb --role r --shutdown
  [ -z "$(effort_calls)" ]
  release_bg
  # no level at all: no call
  printf '[connect:*]\n[agent]\ncommand = claude\n' >"$PROJ/.agent-sandbox"
  trust "$PROJ"
  run_engine "$PE" -- asb --role r claude -p hi
  [ "$status" -eq 0 ]
  [ -z "$(effort_calls)" ]
  [ "${JOINV[*]:1}" = "-p hi" ]
}

@test "[agent] effort under --preset none, and for the agent an asb inside a sandbox runs: before the agent's own arguments, as a launch puts them; not for a verb" {
  printf '[connect:*]\n[agent]\ncommand = claude\neffort = high\n' >"$PROJ/.agent-sandbox"
  trust "$PROJ"
  run_engine -- asb --preset none --role r claude mcp list
  [ "$status" -eq 0 ]
  [[ "$output" == *"stub-agent argv: --effort high mcp list"* ]]
  run_engine -- asb --preset none --role r claude agents
  [ "$status" -eq 0 ]
  [[ "$output" == *"stub-agent argv: agents"* ]]
  # Inside is pid 1 being bubblewrap (_as_inside_sandbox), which a unit test cannot
  # arrange; the engine is sourced and that one test answered yes.
  # shellcheck disable=SC2016 # expanded by the inner bash
  run env -i HOME="$H/home" PATH="$H/bin:/usr/bin:/bin" bash -c '
    cd "$1" && source "$2" && _as_inside_sandbox() { return 0; } && agent_sandbox claude mcp add srv -- npx my-server
  ' _ "$PROJ" "$ENGINE" </dev/null
  [ "$status" -eq 0 ]
  [[ "$output" == *"stub-agent argv: mcp add srv -- npx my-server"* ]] # as it was typed: no file is read there
}

@test "[agent]: an unapproved file's account and levels are not taken, under --preset none and by a join of a role that runs (T103)" {
  printf '[connect:*]\n[agent]\naccount = nobody\neffort = high\n' >"$PROJ/.agent-sandbox"
  run_engine -- asb --preset none --role r claude mcp list
  [ "$status" -eq 0 ]
  [[ "$output" == *"stub-agent argv: mcp list"* ]]
  # approved, the account is the first of the two that counts there
  trust "$PROJ"
  run_engine -- asb --preset none --role r claude mcp list
  [ "$status" -eq 2 ]
  [[ "$output" == *"the account 'nobody' (.agent-sandbox [agent] account)"* ]]
  # a role that runs under its own copy of the file, joined with the command typed
  printf '[connect:*]\n[agent]\neffort = high\n' >"$PROJ/.agent-sandbox"
  trust "$PROJ"
  engine_bg -- asb --role r claude
  printf '[connect:*]\n[agent]\neffort = max\n' >"$PROJ/.agent-sandbox"
  run_engine -- asb --role r claude -p hi
  [ "$status" -eq 0 ]
  [[ "$output" == *"joining role 'r'"* ]]
  [ "${JOINV[*]:1}" = "-p hi" ]
  trust "$PROJ"
  run_engine -- asb --role r claude -p hi
  [ "$status" -eq 0 ]
  [ "${JOINV[*]:1}" = "--effort max -p hi" ]
  run_engine -- asb --role r --agent claude # with none typed
  release_bg
  [ "$status" -eq 0 ]
  [ "${JOINV[*]:1}" = "--effort max" ]
  # a level that is none refuses under --preset none too
  local l
  for l in 'effort = extreme' 'auto-compact = maybe'; do
    printf '[connect:*]\n[agent]\n%s\n' "$l" >"$PROJ/.agent-sandbox"
    trust "$PROJ"
    run_engine -- asb --preset none --role r claude mcp list
    [ "$status" -eq 2 ]
    [[ "$output" == *"[agent] $l is not"*"; refusing the launch"* && "$output" != *"stub-agent argv"* ]]
  done
}

@test "a project's file declares nothing of a profile: each key is said as one that is not read there, and a launch is as without them (T103)" {
  local keys=$'self-contained = yes\nproject-env-set = yes\nby-name-only = yes\nproject-keys = other-key\n' k rest=$'[env]\nPINNED = yes\n[connect:*]\n'
  printf '%s' "$rest" >"$PROJ/.agent-sandbox"
  trust "$PROJ"
  run_engine -- asb --role r claude --version
  [ "$status" -eq 0 ]
  sed -E "s#$H/base/[^/ ]*#SESSION#g; s#http://[0-9a-f]{32}:#http://ID:#g" "$H/argv" >"$H/argv.without"
  printf '%s[agent]\n%s[agent:r]\n%s[claude]\n%scommand = /x\nother-key = 1\n' "$rest" "$keys" "$keys" "$keys" >"$PROJ/.agent-sandbox"
  run_trust 'y\n'
  for k in self-contained project-env-set by-name-only project-keys; do
    [ "$(grep -cF "ignoring unknown [agent] key '$k'" <<<"$output")" -eq 2 ]
    [[ "$output" == *"[claude] key '$k' is not one this profile reads; ignoring"* ]]
  done
  [[ "$output" == *"[claude] key 'command' is not one this profile reads; ignoring"* ]]
  [[ "$output" == *"[claude] key 'other-key' is not one this profile reads; ignoring"* ]] # which project-keys did not make one
  run_engine -- asb --role r claude --version
  [ "$status" -eq 0 ]
  sed -E "s#$H/base/[^/ ]*#SESSION#g; s#http://[0-9a-f]{32}:#http://ID:#g" "$H/argv" >"$H/argv.with"
  cmp "$H/argv.without" "$H/argv.with"
  run ! setenv_value PINNED
}

@test "[agent] effort = -: the review and --check accept it and say the role has no level; a launch runs the agent without one" {
  printf '[connect:*]\n[agent]\ncommand = claude\neffort = high\n[agent:gate]\neffort = -\n' >"$PROJ/.agent-sandbox"
  run_trust 'y\n'
  [[ "$output" == *"[agent:gate] effort = -: the roles gate run at their agent's own effort level, whatever a weaker line says"* ]]
  [[ "$output" != *"not an effort level"* ]]
  [ -f "$CFG/trust/$(printf '%s' "$PROJ" | sha256sum | cut -d' ' -f1)" ]
  run_engine -- asb --check --role gate claude
  [ "$status" -eq 0 ]
  [[ "$output" == *"  effort: none, the agent's own (-, .agent-sandbox [agent:gate])"* ]]
  run_engine -- asb --role gate claude -p hi
  [ "$status" -eq 0 ]
  [ "${JOINV[*]:1}" = "-p hi" ]
  [[ "$output" != *"effort"* ]]
}

@test "[agent] auto-compact (#438): a value that is not one is refused at the review and by --check, naming the values; a launch on a file approved with one refuses" {
  printf '[connect:*]\n[agent:r]\nauto-compact = never\n' >"$PROJ/.agent-sandbox"
  run_trust 'y\n'
  [[ "$output" == *"[agent:r] auto-compact = never: not a value -- one of on off idle-off; a launch refuses it"* ]]
  [[ "$output" == *"a launch refuses this file as it is, so it cannot be approved."* ]]
  [ ! -f "$CFG/trust/$(printf '%s' "$PROJ" | sha256sum | cut -d' ' -f1)" ]
  run_engine -- asb --check --role r claude
  [ "$status" -ne 0 ]
  [[ "$output" == *"[agent:r] auto-compact = never: not a value"* ]]
  # approved anyway (an engine that did not read the key approved it): the launch refuses
  trust "$PROJ"
  run_engine -- asb --role r claude
  [ "$status" -eq 2 ]
  [[ "$output" == *"role 'r': .agent-sandbox [agent:r] auto-compact = never is not a value (on off idle-off); refusing the launch"* ]]
  [ ! -s "$H/join" ]
  # another role does not take the line, nor does an empty value count as one
  run_engine -- asb --role q claude
  [ "$status" -eq 0 ]
  printf '[connect:*]\n[agent]\nauto-compact =\n' >"$PROJ/.agent-sandbox"
  run_review
  [[ "$output" == *"[agent] auto-compact names no value (auto-compact = on off idle-off, or - for none); ignoring"* ]]
}

@test "[agent] auto-compact: [agent:<glob>] beats [agent], whatever the order; - is none for the roles it names, whatever a weaker line or the default for a role says; profile_auto_compact_args once per launch" {
  effort_hook_profiles
  printf '[connect:*]\n[agent:r*]\nauto-compact = idle-off\n[agent]\ncommand = claude\nauto-compact = on\n[agent:gate]\nauto-compact = -\n' >"$PROJ/.agent-sandbox"
  trust "$PROJ"
  run_engine "$PE" -- asb --role r1 claude -p hi
  [ "$status" -eq 0 ]
  [ "$(auto_compact_calls)" = idle-off ]
  [[ "$output" == *"auto-compact: idle-off (.agent-sandbox [agent:r*])"* ]]
  run_engine "$PE" -- asb --role q claude -p hi
  [ "$status" -eq 0 ]
  [ "$(auto_compact_calls)" = on ]
  [[ "$output" == *"auto-compact: on (.agent-sandbox [agent])"* ]]
  # -: no value, no call, nothing said -- not even the default for a role
  run_engine "$PE" -- asb --role gate claude -p hi
  [ "$status" -eq 0 ]
  [ -z "$(auto_compact_calls)" ]
  [[ "$output" != *"auto-compact"* ]]
  # no line: off for a role, nothing for the plain session
  printf '[connect:*]\n[agent]\ncommand = claude\n[agent:gate]\nauto-compact = -\n' >"$PROJ/.agent-sandbox"
  trust "$PROJ"
  run_engine "$PE" -- asb --role r claude -p hi
  [ "$status" -eq 0 ]
  [ "$(auto_compact_calls)" = off ]
  [[ "$output" == *"auto-compact: off (the default for a role)"* ]]
  run_engine "$PE" -- asb claude -p hi
  [ "$status" -eq 0 ]
  [ -z "$(auto_compact_calls)" ]
  run_engine "$PE" -- asb --role gate claude -p hi
  [ -z "$(auto_compact_calls)" ]
  # never for --exec, --check, a verb, --status or --shutdown; once for a join
  run_engine "$PE" -- asb --role r --profile claude --exec true x
  [ "$status" -eq 0 ]
  [ -z "$(auto_compact_calls)" ]
  run_engine "$PE" -- asb --role r --check claude
  [ "$status" -eq 0 ]
  [ -z "$(auto_compact_calls)" ]
  engine_bg "$PE" -- asb --role r claude
  auto_compact_calls >/dev/null
  run_engine "$PE" -- asb --role r claude -p hi
  [ "$status" -eq 0 ]
  [[ "$output" == *"joining role 'r'"* ]]
  [ "$(auto_compact_calls)" = off ]
  run_engine "$PE" -- asb --role r claude agents
  [ "$status" -eq 0 ]
  [ -z "$(auto_compact_calls)" ]
  run_engine "$PE" -- asb --role r --status
  [ -z "$(auto_compact_calls)" ]
  run_engine "$PE" -- asb --role r --shutdown
  [ -z "$(auto_compact_calls)" ]
  release_bg
}

@test "the review and --check show a role's auto-compact value and where it came from, the default for a role included" {
  printf '[connect:*]\n[agent]\nauto-compact = on\n[agent:r1]\nauto-compact = off\n[agent:r*]\nauto-compact = idle-off\n[agent:g]\nauto-compact = -\n' >"$PROJ/.agent-sandbox"
  run_review
  [[ "$output" == *"[agent] auto-compact = on: every role run with auto-compact on, given to their agent by its profile (profile_auto_compact_args) in the briefing's settings"* ]]
  [[ "$output" == *"[agent:r1] auto-compact = off: the roles r1 run with auto-compact off"* ]]
  [[ "$output" == *"[agent:r1] auto-compact = off: role r1 takes the later [agent:r*] auto-compact = idle-off instead"* ]]
  [[ "$output" == *"[agent:g] auto-compact = -: the roles g run with their agent's own default for compaction, whatever a weaker line says, and not the default for a role (off)"* ]]
  trust "$PROJ"
  run_engine -- asb --check --role q claude
  [ "$status" -eq 0 ]
  [[ "$output" == *"  auto-compact: on -- .agent-sandbox [agent]; given by profile claude (profile_auto_compact_args) in the briefing's settings"* ]]
  run_engine -- asb --check --role r2 claude
  [[ "$output" == *"  auto-compact: idle-off -- .agent-sandbox [agent:r*]; given by profile claude (profile_auto_compact_args) in the briefing's settings"* ]]
  [[ "$output" == *"  agent: [agent:r*] auto-compact = idle-off"* ]]
  run_engine -- asb --check --role g claude
  [[ "$output" == *"  auto-compact: none, the agent's own (-, .agent-sandbox [agent:g])"* ]]
  # no line: the default for a role; none for the plain session; the briefing off, said
  printf '[connect:*]\n' >"$PROJ/.agent-sandbox"
  trust "$PROJ"
  run_engine -- asb --check --role q claude
  [[ "$output" == *"  auto-compact: off -- the default for a role; given by profile claude (profile_auto_compact_args) in the briefing's settings"* ]]
  run_engine -- asb --check claude
  [ "$status" -eq 0 ]
  [[ "$output" != *"auto-compact"* ]]
  run_engine AGENT_SANDBOX_BRIEFING=off -- asb --check --role q claude
  [[ "$output" == *"  auto-compact: off -- the default for a role; NOT APPLIED: profile claude gives it in the briefing's settings, and the briefing is off"* ]]
}

@test "[agent] auto-compact under --preset none, and for the agent an asb inside a sandbox runs: no briefing there, so said not applied, once; no settings key passed" {
  printf '[connect:*]\n[agent]\ncommand = claude\n' >"$PROJ/.agent-sandbox"
  trust "$PROJ"
  run_engine -- asb --preset none --role r claude mcp list
  [ "$status" -eq 0 ]
  [[ "$output" == *"stub-agent argv: mcp list"* ]]
  [[ "$output" == *"role 'r': its auto-compact value off (the default for a role) is not applied: profile 'claude' gives it in the briefing's settings (profile_briefing_args), and --preset none gives its agent no briefing"* ]]
  [ "$(grep -c 'is not applied' <<<"$output")" -eq 1 ]
  # a verb: no value at all
  run_engine -- asb --preset none --role r claude agents
  [ "$status" -eq 0 ]
  [[ "$output" != *"auto-compact"* ]]
  # shellcheck disable=SC2016 # expanded by the inner bash
  run env -i HOME="$H/home" PATH="$H/bin:/usr/bin:/bin" bash -c '
    cd "$1" && source "$2" && _as_inside_sandbox() { return 0; } && agent_sandbox claude -p hi
  ' _ "$PROJ" "$ENGINE" </dev/null
  [ "$status" -eq 0 ]
  [[ "$output" == *"stub-agent argv: -p hi"* && "$output" != *"auto-compact"* ]] # of no role there
}

@test "the role's agent: an unapproved file is not read, and no agent anywhere names both places; at a terminal it is asked about once (#355)" {
  printf '[agent]\ncommand = claude -u\n' >"$PROJ/.agent-sandbox"
  run_engine -- asb --role r
  [ "$status" -eq 2 ]
  [[ "$output" == *"no agent for role 'r'. Name it on the line, asb --agent AGENT, or a command"*"or in .agent-sandbox, [agent:r] command = AGENT"* ]]
  [[ "$output" == *".agent-sandbox is not approved, so it was not read: asb --trust"* ]]
  [ ! -s "$H/argv" ]
  command -v script >/dev/null || skip "script(1) is not on PATH: no terminal to test the review on"
  run_engine_tty 'y\n' -- asb --role r
  [ "$status" -eq 0 ]
  [ "$(grep -c 'approve this .agent-sandbox' <<<"$output")" -eq 1 ]
  [[ "$output" == *"approved."* ]]
  [[ "$(cat "$H/join")" == *$'\n-u'* ]]
}

@test "the role's agent at a terminal: an unapproved file is asked about once, declined too, with --agent (#355)" {
  command -v script >/dev/null || skip "script(1) is not on PATH: no terminal to test the review on"
  printf '[agent]\ncommand = claude -u\n' >"$PROJ/.agent-sandbox"
  run_engine_tty 'n\nn\n' -- asb --role r --agent claude
  [ "$(grep -c 'approve this .agent-sandbox' <<<"$output")" -eq 1 ]
  [[ "$output" == *"not approved."* ]]
  [ ! -s "$H/argv" ]
}

@test "a launch at a terminal: the file approved, then a link's record cannot be written: said with its path, no not approved., and the launch goes on (#487)" {
  command -v script >/dev/null || skip "script(1) is not on PATH: no terminal to test the review on"
  pending_link
  local lrec
  lrec="$CFG/trust/$(printf '%s' "$PROJ" | sha256sum | cut -d' ' -f1).links"
  mkdir "$lrec.lock"
  printf '[allow]\npypi.org\n' >"$PROJ/.agent-sandbox"
  run_engine_tty 'y\ny\n' -- asb claude --version
  [ "$status" -eq 0 ]
  [[ "$output" == *"approve this .agent-sandbox for $PROJ? [y/N] agent-sandbox: approved."* ]]
  [[ "$output" == *"approve this link for $PROJ? [y/N] agent-sandbox: the link's record could not be written to $lrec.lock; the file's approval stands, and the link stays unapproved (asked again at the next review)."* ]]
  [[ "$output" != *"not approved"* ]]
  [[ "$output" == *"session allowlist: pypi.org"* ]]
  [ -s "$H/argv" ]
}

@test "the role's agent at a terminal: the file approved, then a link's record cannot be written: said with its path, no not approved., and the launch goes on (#487)" {
  command -v script >/dev/null || skip "script(1) is not on PATH: no terminal to test the review on"
  pending_link
  local lrec
  lrec="$CFG/trust/$(printf '%s' "$PROJ" | sha256sum | cut -d' ' -f1).links"
  mkdir "$lrec.lock"
  printf '[agent]\ncommand = claude -u\n' >"$PROJ/.agent-sandbox"
  run_engine_tty 'y\ny\n' -- asb --role r
  [ "$status" -eq 0 ]
  [ "$(grep -c 'approve this .agent-sandbox' <<<"$output")" -eq 1 ]
  [[ "$output" == *"approve this .agent-sandbox for $PROJ? [y/N] agent-sandbox: approved."* ]]
  [[ "$output" == *"approve this link for $PROJ? [y/N] agent-sandbox: the link's record could not be written to $lrec.lock; the file's approval stands, and the link stays unapproved (asked again at the next review)."* ]]
  [[ "$output" != *"not approved"* ]]
  [[ "$(cat "$H/join")" == *$'\n-u'* ]]
}

@test "a launch at a terminal: the file's approval cannot be written: said with its path, not approved., and the launch refuses (#487)" {
  command -v script >/dev/null || skip "script(1) is not on PATH: no terminal to test the review on"
  local rec
  rec="$CFG/trust/$(printf '%s' "$PROJ" | sha256sum | cut -d' ' -f1)"
  mkdir -p "$rec" # the digest cannot be written
  printf '[allow]\npypi.org\n' >"$PROJ/.agent-sandbox"
  run_engine_tty 'y\n' -- asb claude --version
  [ "$status" -eq 1 ]
  [[ "$output" == *"approve this .agent-sandbox for $PROJ? [y/N] agent-sandbox: the approval could not be written to $rec: not approved."* ]]
  [[ "$output" == *"agent-sandbox: not approved."* ]]
  # no raw error
  [[ "$output" != *"Is a directory"* ]]
  [ ! -s "$H/argv" ]
}

@test "the role's agent: with the file changed since approval and the role running, a launch with no command says so (#355)" {
  printf '[agent]\ncommand = claude -u\n' >"$PROJ/.agent-sandbox"
  trust "$PROJ"
  engine_bg -- asb --role r claude
  printf '# edited\n' >>"$PROJ/.agent-sandbox"
  run_engine -- asb --role r
  release_bg
  [ "$status" -eq 2 ]
  [[ "$output" == *"role r is running; .agent-sandbox changed since you approved it: re-approve with asb --trust, or type the command"* ]]
  # not running: the plain sentence
  run_engine -- asb --role r
  [[ "$output" == *".agent-sandbox is not approved, so it was not read: asb --trust"* ]]
}

@test "the review says when a later [agent:<glob>] line takes a role an earlier section names exactly; --check shows the agent that wins (#355)" {
  printf '[agent:r1]\ncommand = claude -exact\n[agent:r*]\ncommand = claude -glob\n[agent:q1]\ncommand = claude -q\n[agent:q*]\ncommand = claude -qq\n[agent:q1]\ncommand = claude -q2\n' >"$PROJ/.agent-sandbox"
  run_trust 'n\n'
  [[ "$output" == *"[agent:r1] command = claude -exact: role r1 takes the later [agent:r*] command = claude -glob instead (among suffixed sections the later line wins)"* ]]
  # q1 is named again after the glob: its own later line is what it takes, nothing to say
  [[ "$output" != *"role q1 takes"* ]]
  trust "$PROJ"
  run_engine -- asb --check --role r1
  [ "$status" -eq 0 ]
  [[ "$output" == *$'\n'"  agent: claude -glob -- .agent-sandbox [agent:r*] wins"$'\n'"  agent: [agent:r1] command = claude -exact"$'\n'* ]]
  run_engine -- asb --check --role r1 --agent claude
  [ "$status" -eq 0 ]
  [[ "$output" == *$'\n'"  agent: claude -- named on the line, over any line below"$'\n'"  agent: [agent:r1] command = claude -exact"$'\n'* ]]
}
