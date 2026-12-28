#!/usr/bin/env bats
# asb --init MODEL [ROLE=N ...] [--env NAME] (#225): a project's .agent-sandbox, .asb/,
# purpose files, coord index and clones, written from a development model. Real git;
# conda is a stub that records what it was asked and makes the prefix.
# This file: environments, where the whole asb is run or a role launched -- conda bases (T57),
# --shared-env (#268), agent-sandbox's conda root. The rest: tests/python/test_init_conda.py (T94).
# The helpers several of the init-*.bats files use: tests/helpers/init.bash.
load "$BATS_TEST_DIRNAME/../helpers/init"

setup() {
  load "$BATS_TEST_DIRNAME/../helpers/common"
  make_harness
  PROJ="$(cd "$H/proj" && pwd -P)"
  git -C "$PROJ" init -q
  git -C "$PROJ" config user.name tester
  git -C "$PROJ" config user.email tester@example.org
  git -C "$PROJ" commit -q --allow-empty -m init
  cat >"$H/bin/conda-stub" <<'STUB'
#!/usr/bin/env bash
printf '%s\n' "$*" >>"${CONDA_LOG:?}"
while [[ $# -gt 0 ]]; do [[ "$1" == -p ]] && { mkdir -p "$2/conda-meta"; break; }; shift; done
STUB
  chmod +x "$H/bin/conda-stub"
}

# a test that takes write permission away gives it back, so bats can clean up; the
# processes a faked running sandbox stood on (running, below) end
teardown() {
  [[ -z "${H:-}" ]] || chmod -R u+w "$H" 2>/dev/null || true
  local pid
  if [[ -n "${H:-}" && -f "$H/shm" ]]; then
    rm -rf -- "$(cat "$H/shm")"
  fi
  if [[ -n "${H:-}" && -f "$H/sleeps" ]]; then
    while read -r pid; do kill "$pid" 2>/dev/null || true; done <"$H/sleeps"
  fi
  return 0
}
# roles_in FILE -- every role FILE names, one per line: a pattern's instance 1 for its `*`.
roles_in() {
  sed -n 's/^\[[a-z-]*:\([^]]*\)\].*/\1/p' "$1" | sed 's/\*/1/' | grep -vx default | sort -u
}
# sbx_check ROLE / sbx_launch ROLE -- `--check --role ROLE`, and a launch of it, under the
# sandbox base.
sbx_check() {
  engine_cmd
  run bash -c 'cd "$1" && env -i HOME="$2" PATH="$3" AGENT_SANDBOX_CONDA_BASE=sandbox "${@:4}" --profile claude --check --role "$0" 2>&1 </dev/null' \
    "$1" "$PROJ" "$H/home" "$H/bin:/usr/bin:/bin" "${ENGINE_CMD[@]}"
}
sbx_launch() { run_engine AGENT_SANDBOX_CONDA_BASE=sandbox AGENT_SANDBOX_NET=open CONDA_LOG="$H/mm.log" -- asb --role "$1" claude --version; }

# sbx_model "MODEL ARGS" -- under agent-sandbox's conda root (sandbox_base first),
# `--init MODEL ARGS --env dev`, approved, and every role the file names passes --check,
# none refused as the control plane. Sets EP, the environment's prefix.
sbx_model() {
  local r df="$PROJ/.agent-sandbox"
  EP="$ROOT/envs/$PDIR/dev"
  # shellcheck disable=SC2086 # the model and its counts, as words
  init AGENT_SANDBOX_CONDA_BASE=sandbox CONDA_LOG="$H/mm.log" -- $1 --env dev
  [ "$status" -eq 0 ]
  [ -d "$EP" ]
  grep -qF "$EP" "$df"
  approve
  [ "$status" -eq 0 ]
  [[ "$output" != *"control plane"* ]]
  for r in $(roles_in "$df"); do
    sbx_check "$r"
    [ "$status" -eq 0 ]
    [[ "$output" != *"control plane"* ]]
  done
}
# sbx_launch_has ROLE -- a launch of ROLE under agent-sandbox's conda root succeeds.
sbx_launch_has() {
  sbx_launch "$1"
  [ "$status" -eq 0 ]
  [[ "$output" != *"control plane"* ]]
}

# same NAME -- every file snap NAME hashed (below) as it was then: purpose files, the
# dot-file and the rest of .asb/ but the clones
same() {
  snap "$1.after"
  diff "$H/snap.$1" "$H/snap.$1.after"
}

# ---- --env NAME under the base the model's roles launch with (#432) ----------------
# two_bases -- the host has conda ($H/base, empty), and agent-sandbox's conda root has this
# project's dev built; a stub micromamba clones as conda-stub does. ROOT, PDIR as
# sandbox_base; RP the root's dev, HP the host base's.
two_bases() {
  ROOT="$H/home/.local/share/agent-sandbox/conda" PDIR="$(project_env_dir "$PROJ")"
  RP="$ROOT/envs/$PDIR/dev" HP="$H/base/envs/dev"
  mkdir -p "$RP/conda-meta" "$H/base/envs" "$H/home/.local/share/agent-sandbox/micromamba/bin"
  cp "$H/bin/conda-stub" "$H/home/.local/share/agent-sandbox/micromamba/bin/micromamba"
}
# hinit [VAR=value ...] -- ARGS: init with the host's conda (two_bases), conda's log in $H/conda.log
hinit() {
  local -a envs=()
  while [[ $# -gt 0 && "$1" != -- ]]; do
    envs+=("$1")
    shift
  done
  init MAMBA_ROOT_PREFIX="$H/base" CONDA_EXE="$H/bin/conda-stub" CONDA_LOG="$H/conda.log" ${envs[@]+"${envs[@]}"} "$@"
}

# bases P B -- "PREFIXES BASES BAD" for the dot-file: the lines `prefix = P ...`, the base
# lines, and those base lines that are not `base = B` right after a `prefix = P` line in a
# [conda...] section
bases() {
  awk -v p="prefix = $1 " -v b="base = $2" '
    /^\[/ { s = $0 }
    index($0, p) == 1 { np++; after = 1; next }
    /^[ \t]*base[ \t]*=/ { nb++; if (!after || $0 != b || s !~ /^\[conda[]:]/) bad++ }
    { after = 0 }
    END { print np + 0, nb + 0, bad + 0 }' <(dot_view "$PROJ/.agent-sandbox") # T83: dot_view
}

@test "--conda-base and the variable naming two bases, either against a base line for the model's roles, or against the environment's place: refused, exit 2, nothing written (T57)" {
  two_bases
  # shellcheck disable=SC2088 # the ~ the engine writes for $HOME
  local df="$PROJ/.agent-sandbox" root="~/.local/share/agent-sandbox/conda/envs"
  mkdir -p "$HP/conda-meta"
  # the flag and the variable
  hinit AGENT_SANDBOX_CONDA_BASE=host -- github --conda-base sandbox --env dev
  [ "$status" -eq 2 ]
  [ "$output" = "agent-sandbox: --init: --conda-base sandbox and AGENT_SANDBOX_CONDA_BASE=host name two conda bases for one environment; nothing was written -- unset the variable, or give both the same base" ]
  [ ! -e "$df" ]
  [ ! -e "$PROJ/.asb" ]
  # the flag against the base lines an --init recorded
  hinit -- roles --conda-base sandbox --env dev
  [ "$status" -eq 0 ]
  snap first
  hinit -- roles --conda-base host
  [ "$status" -eq 2 ]
  [[ "$output" == *$'\n'"agent-sandbox: --init: --conda-base host: .agent-sandbox has a base line that gives roles of model 'roles' the other conda base, and --init never changes a base line; nothing was written -- edit it or remove it, then agent-sandbox --trust, or run --init with that base. The lines:"$'\n'"    line "*", in [conda:planner-*]: base = sandbox"$'\n'* ]]
  [ "$(grep -c '^    line [0-9]*, in \[conda:[a-z*-]*\]: base = sandbox$' <<<"$output")" -eq 6 ]
  same first
  hinit -- roles --conda-base host --env dev
  [ "$status" -eq 2 ]
  [[ "$output" == *"--init: --conda-base host: .agent-sandbox has a base line"* ]]
  same first
  # the file's environment under agent-sandbox's root, the flag naming the host's (a file
  # with no base line yet, as an --init before them wrote it)
  sed -i '/^[[:space:]]*base = sandbox$/d' "$df" # T83: items indented
  snap first
  hinit -- roles --conda-base host
  [ "$status" -eq 2 ]
  [[ "$output" == *$'\n'"agent-sandbox: --init: --conda-base host: the environment's prefix, $root/$PDIR/dev, is under agent-sandbox's conda root, $root/, where the sandbox base keeps its environments -- not an environment of the host base, which every role would launch under; nothing was written -- run --init with --conda-base sandbox, or give an environment of the host base" ]]
  same first
  hinit AGENT_SANDBOX_CONDA_BASE=host -- roles
  [ "$status" -eq 2 ]
  [[ "$output" == *"--init: AGENT_SANDBOX_CONDA_BASE=host: the environment's prefix, $root/$PDIR/dev, is under agent-sandbox's conda root"* ]]
  same first
  # a path under the host's base, the flag naming agent-sandbox's
  rm -rf "$df" "$PROJ/.asb"
  hinit -- github --conda-base sandbox --env "$HP"
  [ "$status" -eq 2 ]
  [ "$output" = "agent-sandbox: --init: --conda-base sandbox: the environment's prefix, $HP, is under the host's conda base, $H/base/envs/ -- not an environment of the sandbox base, which every role would launch under; nothing was written -- run --init with --conda-base host, or give an environment of the sandbox base" ]
  [ ! -e "$df" ]
  [ ! -e "$PROJ/.asb" ]
  # elsewhere, either base is the user's word: recorded
  mkdir -p "$PROJ/envs/x/conda-meta"
  hinit -- github --conda-base sandbox --env "$PROJ/envs/x"
  [ "$status" -eq 0 ]
  [ "$(bases "$PROJ/envs/x" sandbox)" = "1 1 0" ]
  # a base line for another model's roles only has no say
  printf '[conda:planner-*]\nbase = host\n' >>"$df"
  hinit -- github --conda-base sandbox --env "$PROJ/envs/x"
  [ "$status" -eq 0 ]
  [[ "$output" == *"already in [conda:gh-*]: base = sandbox"* ]]
}

@test "--conda-base with no environment, or with another word than host or sandbox: refused, exit 2, nothing written (T57)" {
  two_bases
  local df="$PROJ/.agent-sandbox"
  hinit -- roles --conda-base sandbox
  [ "$status" -eq 2 ]
  [ "$output" = "agent-sandbox: --init: --conda-base sandbox: no environment for it to apply to -- give one with --env NAME or --shared-env NAME; nothing was written" ]
  [ ! -e "$df" ]
  [ ! -e "$PROJ/.asb" ]
  # a file written without one: still none
  hinit -- roles --no-env
  [ "$status" -eq 0 ]
  snap first
  hinit -- roles --conda-base host
  [ "$status" -eq 2 ]
  [[ "$output" == *"--init: --conda-base host: no environment for it to apply to"* ]]
  same first
  hinit -- roles --conda-base Sandbox --env dev
  [ "$status" -eq 2 ]
  [ "$output" = "agent-sandbox: --init: --conda-base 'Sandbox': the base is host or sandbox" ]
  hinit -- roles --env dev --conda-base
  [ "$status" -eq 2 ]
  [ "$output" = "agent-sandbox: --init: --conda-base needs a base: host or sandbox" ]
  same first
}

@test "--shared-env: another project's env, read-only for every role, never cloned or built here; a layer over it for the roles that install; its editable sources declared (#268)" {
  shared_env torch-dev
  local ep="$H/conda/envs/torch-dev" df="$PROJ/.agent-sandbox"
  init MAMBA_ROOT_PREFIX="$H/conda" CONDA_EXE="$H/bin/conda-stub" CONDA_LOG="$H/conda.log" -- roles planner=1 implementer=1 reviewer=1 --shared-env torch-dev
  [ "$status" -eq 0 ]
  [[ "$output" == *"(P1 I1 R1 S G)"* ]] # no setup role: the env is built by the project that owns it
  [[ "$output" == *"--init: torch-dev is another project's environment ($ep): activated read-only, never cloned or built here"* ]]
  [[ "$output" == *"it imports from $H/src/torch, $H/src/vision (editable installs)"* ]]
  [ ! -e "$H/conda.log" ]
  [ ! -e "$PROJ/.asb/impl/1/.env" ] # nothing cloned
  run ! grep -qE '^\[(connect|net|briefing):setup\]' "$df"
  [ ! -e "$PROJ/.asb/roles/setup.md" ]
  run ! grep -qE '^write = 1' <(dot_view "$df")            # the Supervisor does not write into it
  run ! grep -qF 'prefix = .asb/impl/' "$df"               # no Implementer env of its own
  [ "$(dot_view "$df" | grep -c "^prefix = $ep ")" -eq 5 ] # every role activates it
  [ "$(dot_view "$df" | grep -c "^$H/src/torch/ = read-only")" -eq 5 ]
  [ "$(dot_view "$df" | grep -c "^$H/src/vision/ = read-only")" -eq 5 ]
  run ! grep -qF "$ep/lib" "$df" # a path inside the env is not a source
  dot_view "$df" | grep -A8 -xF '[connect:implementer-1]' | grep -q "^$ep/ = copy-on-write"
  dot_view "$df" | sed -n '/^\[connect:supervisor\]$/,/^\[/p' | grep -q "^$ep/ = copy-on-write"
  grep -qF "\`torch-dev\`, another project's, read-only to" "$PROJ/.asb/roles/implementer-1.md"
  run ! grep -qF 'conda env update -p' "$PROJ/.asb/roles/implementer-1.md"
  grep -qF "\`torch-dev\` is another project's: you do not" "$PROJ/.asb/roles/supervisor.md"
  run ! grep -qF '#@' "$PROJ/.asb/roles/supervisor.md"
}

@test "--check names an active env's editable sources a role cannot read, with the --apply line; a declared one is not named (#268)" {
  shared_env torch-dev
  local ep="$H/conda/envs/torch-dev"
  printf '[conda]\nprefix = %s\n' "$ep" >"$PROJ/.agent-sandbox"
  engine_cmd
  run bash -c 'cd "$1" && printf "y\nn\n" | env -i HOME="$2" PATH="$3" MAMBA_ROOT_PREFIX="$4" "${@:5}" --trust 2>&1' _ "$PROJ" "$H/home" "$H/bin:/usr/bin:/bin" "$H/conda" "${ENGINE_CMD[@]}"
  [ "$status" -eq 0 ]
  engine_cmd
  run bash -c 'cd "$1" && env -i HOME="$2" PATH="$3" MAMBA_ROOT_PREFIX="$4" "${@:5}" --profile claude --check 2>&1 </dev/null' _ "$PROJ" "$H/home" "$H/bin:/usr/bin:/bin" "$H/conda" "${ENGINE_CMD[@]}"
  [ "$status" -eq 0 ]
  [[ "$output" == *"The conda env $ep imports from source trees this role cannot read (editable installs):"* ]]
  [[ "$output" == *"  $H/src/torch -- its imports fail inside; to declare it: "*"--apply '[connect]' '$H/src/torch/ = read-only'"* ]]
  [[ "$output" == *"  $H/src/vision -- its imports fail inside"* ]]
  printf '[connect]\n%s/src/torch/ = read-only\n' "$H" >>"$PROJ/.agent-sandbox"
  engine_cmd
  run bash -c 'cd "$1" && printf "y\nn\n" | env -i HOME="$2" PATH="$3" MAMBA_ROOT_PREFIX="$4" "${@:5}" --trust 2>&1' _ "$PROJ" "$H/home" "$H/bin:/usr/bin:/bin" "$H/conda" "${ENGINE_CMD[@]}"
  engine_cmd
  run bash -c 'cd "$1" && env -i HOME="$2" PATH="$3" MAMBA_ROOT_PREFIX="$4" "${@:5}" --profile claude --check 2>&1 </dev/null' _ "$PROJ" "$H/home" "$H/bin:/usr/bin:/bin" "$H/conda" "${ENGINE_CMD[@]}"
  [ "$status" -eq 0 ]
  [[ "$output" != *"$H/src/torch -- its imports fail"* ]]
  [[ "$output" == *"$H/src/vision -- its imports fail"* ]]
}

@test "a source whose path cannot be written as a line of [connect]: --shared-env does not declare it and says so, and --check gives no --apply line; each shows its name with what prints" {
  shared_env torch-dev
  local ep="$H/conda/envs/torch-dev" odd line
  odd="$H/src/$(printf 'a\033[2K = read-write #x')"
  mkdir -p "$odd"
  printf '%s\n' "$odd" >"$ep/lib/python3.12/site-packages/odd.pth"
  init MAMBA_ROOT_PREFIX="$H/conda" -- github --shared-env torch-dev
  [ "$status" -eq 0 ]
  [[ "$output" != *$'\033'* ]]
  [[ "$output" == *"it imports from $H/src/a^[[2K = read-write #x too (an editable install), whose path cannot be written as a line of [connect]: not declared"* ]]
  run ! grep -qF "$H/src/a" "$PROJ/.agent-sandbox"
  [ "$(dot_view "$PROJ/.agent-sandbox" | grep -c "^$H/src/torch/ = read-only")" -eq 1 ]
  rm "$PROJ/.agent-sandbox"
  engine_cmd
  run bash -c 'cd "$1" && env -i HOME="$2" PATH="$3" CONDA_PREFIX="$4" "${@:5}" --profile claude --check 2>&1 </dev/null' _ "$PROJ" "$H/home" "$H/bin:/usr/bin:/bin" "$ep" "${ENGINE_CMD[@]}"
  [ "$status" -eq 0 ]
  [[ "$output" != *$'\033'* ]]
  line="$(grep -F "$H/src/a" <<<"$output")"
  [ "$line" = "  $H/src/a^[[2K = read-write #x -- its imports fail inside; its path cannot be written as a line of [connect]" ]
}

# ---- environments under agent-sandbox's conda root: a directory per project ----------
@test "under agent-sandbox's conda root, the roles model's every role passes --check, and its setup role and a role with no line of the environment launch" {
  sandbox_base
  sbx_model "roles planner=1 implementer=1 reviewer=1"
  sbx_launch_has setup
  argv_has --bind "$EP" "$EP" # it builds the environment
  sbx_launch_has planner-1
  # its [conda] prefix only, no line of its own: not built yet, so not activated
  [[ "$output" == *"is not a conda env yet (no conda-meta/ in $EP)"* ]]
  run ! argv_has --bind "$EP" "$EP"
  run ! argv_has --overlay-src "$EP"
}

@test "under agent-sandbox's conda root, the github model's every role passes --check, and gh-setup and a gh-* role over the environment launch" {
  sandbox_base
  sbx_model github
  sbx_launch_has gh-setup
  argv_has --bind "$EP" "$EP"
  sbx_launch_has gh-review-1
  argv_has --overlay-src "$EP" # its layer over it
}

@test "under agent-sandbox's conda root, the market model's every role passes --check, and a market role over the environment launches" {
  sandbox_base
  mkdir -p "$ROOT/envs/$PDIR/dev/conda-meta" # no setup role: it takes a built one
  sbx_model market
  sbx_launch_has market-1
  argv_has --overlay-src "$EP"
}

@test "under agent-sandbox's conda root, a [conda] name whose prefix is longer than 255 bytes is refused at the launch" {
  sandbox_base
  local name
  name="$(printf 'n%.0s' $(seq 1 $((256 - ${#ROOT} - ${#PDIR} - 7))))"
  ((${#ROOT} + 6 + ${#PDIR} + 1 + ${#name} == 256)) # <root>/envs/<dir>/<name>
  printf '[conda]\nbase = sandbox\nname = %s\n' "$name" >"$PROJ/.agent-sandbox"
  approve
  run_engine -- asb claude --version
  [ "$status" -ne 0 ]
  [[ "$output" == *".agent-sandbox: [conda] name = $name: the conda prefix $ROOT/envs/$PDIR/$name is 256 bytes, longer than 255"* ]]
}

@test "under agent-sandbox's conda root, the roles that install launch over another project's environment, given by its path" {
  sandbox_base
  local other="$ROOT/envs/-elsewhere-torch/torch-dev" r
  mkdir -p "$other/conda-meta" "$ROOT/envs/$PDIR/torch-dev/conda-meta" # and one of that name of its own
  init AGENT_SANDBOX_CONDA_BASE=sandbox -- roles planner=1 implementer=1 reviewer=1 --shared-env "$other"
  [ "$status" -eq 0 ]
  approve
  [ "$status" -eq 0 ]
  for r in implementer-1 supervisor; do
    sbx_check "$r"
    [ "$status" -eq 0 ]
    [[ "$output" != *"control plane"* ]]
    sbx_launch "$r"
    [ "$status" -eq 0 ]
    argv_has --overlay-src "$other"
    [ "$(setenv_value CONDA_PREFIX)" = "$other" ]
  done
}
