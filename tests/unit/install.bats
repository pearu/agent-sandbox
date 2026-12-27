#!/usr/bin/env bats
# `asb --install AGENT[@VERSION] [--from FILE]` (#6): the host-side installer. A scratch
# profile, `fake`, has its own trivial resolver that reads a fake release source,
# $SRC/VERSION/{asset,sum,size}, given as AGENT_SANDBOX_INSTALL_BASE; the engine
# downloads the asset with curl from file://, checks it, and installs it under the
# state directory. Nothing here reaches the network. The claude profile's own resolver,
# with its signed manifest, is tested end to end in profile-claude/install.bats. These are the
# whole runs, for what the engine hands over; what an install does is tested in
# tests/python/test_install.py and test_tarball.py.

setup() {
  load "$BATS_TEST_DIRNAME/../helpers/common"
  make_harness
  P="$H/profiles2"
  F="$P/fake"
  SRC="$H/src"
  ST="$H/home/.local/state/agent-sandbox"
  I="$ST/fake/install"
  mkdir -p "$F" "$SRC"
  printf ':\n' >"$F/profile.sh"
  printf '[agent]\ncommand = fakeagent\ninstall = file\n' >"$F/agent-sandbox"
  printf '1.0.0\n1.1.0 pinned\n' >"$F/versions"
  # The fake resolver: VERSION's asset, its SHA-256 and size from the source; the
  # platform and the gpg it would run recorded beside it.
  cat >"$F/resolve.sh" <<'EOF'
#!/usr/bin/env bash
v="$1" plat="$2" base="${3:?no BASE}"
d="${base#file://}/$v"
[[ -f "$d/sum" ]] || { echo "fake resolve.sh: no release $v" >&2; exit 1; }
printf '%s\n' "$plat" >"$d/platform"
printf '%s\n' "$(command -v gpg || echo none)" >"$d/gpg"
if [[ -f "$d/printed" ]]; then cat "$d/printed"; exit 0; fi
printf 'file://%s/asset\t%s\t%s\n' "$d" "$(cat "$d/sum")" "$(cat "$d/size" 2>/dev/null)"
EOF
  chmod +x "$F/resolve.sh"
}

# release VERSION FILE [size] -- the source's VERSION: FILE as its asset, its SHA-256,
# and with `size` its size too.
release() {
  mkdir -p "$SRC/$1"
  cp "$2" "$SRC/$1/asset"
  sha256sum "$SRC/$1/asset" | cut -d' ' -f1 >"$SRC/$1/sum"
  [[ "${3:-}" != size ]] || stat -c %s "$SRC/$1/asset" >"$SRC/$1/size"
}

# binary TEXT -- a fake agent binary at $H/bin-TEXT, printing TEXT.
binary() {
  printf '#!/bin/sh\necho %s\n' "$1" >"$H/bin-$1"
  printf '%s' "$H/bin-$1"
}

# install WORDS... -- asb --install WORDS, with the fake profile and source.
install() {
  run_engine AGENT_SANDBOX_PROFILE_DIR="$P" AGENT_SANDBOX_INSTALL_BASE="$SRC" -- asb --install "$@"
}

# nothing_left -- the install directory holds no version and no temporary directory.
nothing_left() {
  [ -z "$(find "$I" -mindepth 1 -maxdepth 1 ! -name current 2>/dev/null)" ]
}

@test "--install AGENT: the pin, downloaded, checked, in <state>/AGENT/install/VERSION/, made current" {
  require_host "asb --install is the host's; the engine refuses it inside a sandbox"
  release 1.1.0 "$(binary v110)" size
  # the tools env, whose gpg the resolver is to find before the host's
  local tools="$H/home/.local/share/agent-sandbox/tools"
  mkdir -p "$tools/a/bin" "$tools/a/engine-bin"
  ln -s a "$tools/current"
  printf '#!/bin/sh\n' >"$tools/a/engine-bin/gpg"
  chmod +x "$tools/a/engine-bin/gpg"
  install fake
  [ "$status" -eq 0 ]
  [ "$(cat "$SRC/1.1.0/gpg")" = "$tools/a/engine-bin/gpg" ]
  local plat
  plat="$(uname -m)-gnu"
  [ "$(cat "$SRC/1.1.0/platform")" = "$plat" ]
  [ "$output" = "agent-sandbox: --install: downloading fake 1.1.0 for $plat, 0 MB, from file://$SRC/1.1.0/asset
agent-sandbox: --install: fake 1.1.0 is installed at ~/.local/state/agent-sandbox/fake/install/1.1.0/fakeagent, and is now fake's current version" ]
  [ "$("$I/1.1.0/fakeagent")" = v110 ]
  [ "$(readlink "$I/current")" = 1.1.0 ]
  [ "$(find "$I" -mindepth 1 -printf '%P\n' | sort | paste -sd' ')" = "1.1.0 1.1.0/fakeagent current" ]
  # a refusal has the name that asb was called by
  ln -s asb "$H/bin/box"
  printf '1.0.0\n' >"$F/versions"
  run_engine AGENT_SANDBOX_PROFILE_DIR="$P" -- box --install fake
  [ "$status" -eq 2 ]
  [[ "$output" == *"name one of its versions: box --install fake@VERSION (listed: 1.0.0)" ]]
  [ ! -s "$H/argv" ]
}

@test "--install: refused inside a sandbox, and with anything else on the line (2)" {
  release 1.1.0 "$(binary v110)"
  # by the marker alone; where pid 1 is bubblewrap too, no such line is taken at all
  # shellcheck disable=SC2016 # the inner shell's
  run env -i HOME="$H/home" PATH="$H/bin:/usr/bin:/bin" AGENT_SANDBOX_PROFILE_DIR="$P" AGENT_SANDBOX_INSTALL_BASE="$SRC" AGENT_SANDBOX=1 bash -c \
    'source "$1"; _as_pid1_bwrap() { return 1; }; agent_sandbox --install fake' _ "$ENGINE"
  [ "$status" -eq 2 ]
  [ "$output" = "agent-sandbox: --install runs on the host: it downloads the agent there, for every sandbox to run; a role proposes the line, you run it." ]
  local words
  for words in "--install" "--install fake extra" "--verbose --install fake" "--install fake --from" \
    "--install --from x" "--install fake --to x" "--install fake --from x y" \
    "--install fake --sha256 s --from x" "--install fake --from x --sha256 s extra"; do
    # shellcheck disable=SC2086 # the words, split
    run_engine AGENT_SANDBOX_PROFILE_DIR="$P" -- asb $words
    [ "$status" -eq 2 ]
    [[ "$output" == "agent-sandbox: --install takes "*"nothing else on the line"*": asb --install AGENT[@VERSION] [--from FILE [--sha256 SUM]]" ]]
  done
  # --sha256 without --from
  run_engine AGENT_SANDBOX_PROFILE_DIR="$P" -- asb --install fake --sha256 "$(cat "$SRC/1.1.0/sum")"
  [ "$status" -eq 2 ]
  [ "$output" = "agent-sandbox: --install: --sha256 checks a local file, so it needs --from FILE: asb --install AGENT[@VERSION] --from FILE --sha256 SUM" ]
  [ ! -e "$ST/fake" ]
  [ ! -s "$H/argv" ]
}

@test "--install --from FILE --sha256 SUM: offline, the resolver never run; a wrong or malformed SUM installs nothing" {
  require_host "asb --install is the host's; the engine refuses it inside a sandbox"
  # a resolver that must not run: it fails and leaves a mark
  printf '#!/bin/sh\ntouch "%s"\nexit 1\n' "$H/resolver-ran" >"$F/resolve.sh"
  binary v110 >/dev/null
  binary v999 >/dev/null
  local good bad
  good="$(sha256sum "$H/bin-v110" | cut -d' ' -f1)"
  bad="$(sha256sum "$H/bin-v999" | cut -d' ' -f1)"
  install fake --from "$H/bin-v110" --sha256 "$bad"
  [ "$status" -eq 1 ]
  [[ "$output" == *"agent-sandbox: --install: the SHA-256 of $H/bin-v110 is $good, not the $bad given (--sha256); nothing installed" ]]
  nothing_left
  local sum
  for sum in "${good^^}" "${good:1}" "${good}0" "not-a-sum"; do
    install fake --from "$H/bin-v110" --sha256 "$sum"
    [ "$status" -eq 2 ]
    [ "$output" = "agent-sandbox: --install: --sha256 '$sum' is not a SHA-256: 64 lowercase hexadecimal digits" ]
  done
  install fake --from "$H/bin-v110" --sha256 "$good"
  [ "$status" -eq 0 ]
  [ "$output" = "agent-sandbox: --install: fake 1.1.0 from $H/bin-v110, checked against the SHA-256 given (--sha256)
agent-sandbox: --install: fake 1.1.0 is installed at ~/.local/state/agent-sandbox/fake/install/1.1.0/fakeagent, and is now fake's current version" ]
  [ "$("$I/1.1.0/fakeagent")" = v110 ]
  # a version outside the table, offline too
  install fake@2.0.0 --from "$H/bin-v999" --sha256 "$bad"
  [ "$status" -eq 0 ]
  [[ "$output" == "agent-sandbox: --install: fake 2.0.0 is not in profile 'fake''s versions table: it has not been tested with asb"*"and is now fake's current version (untested with asb)" ]]
  [ ! -e "$H/resolver-ran" ]
}

# ---- a tarball: [agent] install = tar PATH ---------------------------------------------

# tarball NAME SPEC... -- $H/NAME.tar.gz made with python's tarfile from SPECs:
# `f:NAME` a file (executable), `d:NAME` a directory, `l:NAME:TARGET` a symlink,
# `h:NAME:TARGET` a hard link, `p:NAME` a fifo.
tarball() {
  local out="$H/$1.tar.gz"
  shift
  python3 -I -c '
import io, sys, tarfile
with tarfile.open(sys.argv[1], "w:gz") as t:
    for s in sys.argv[2:]:
        k, name, *rest = s.split(":")
        ti = tarfile.TarInfo(name)
        ti.mode = 0o755
        if k == "f":
            data = b"#!/bin/sh\necho tree\n"
            ti.size = len(data)
            t.addfile(ti, io.BytesIO(data))
            continue
        ti.type = {"d": tarfile.DIRTYPE, "l": tarfile.SYMTYPE, "h": tarfile.LNKTYPE, "p": tarfile.FIFOTYPE}[k]
        ti.linkname = rest[0] if rest else ""
        t.addfile(ti)
' "$out" "$@"
  printf '%s' "$out"
}

@test "--install, tar PATH: the tree unpacked, the binary at PATH, its siblings and inside symlinks kept" {
  require_host "asb --install is the host's; the engine refuses it inside a sandbox"
  printf '[agent]\ninstall = tar pkg/bin/fakeagent\n' >"$F/agent-sandbox"
  release 1.1.0 "$(tarball good d:pkg d:pkg/bin f:pkg/bin/fakeagent f:pkg/lib/helper l:pkg/bin/h:../lib/helper l:pkg/self:. h:pkg/bin/hard:pkg/lib/helper)"
  install fake
  [ "$status" -eq 0 ]
  [[ "$output" == *"fake 1.1.0 is installed at ~/.local/state/agent-sandbox/fake/install/1.1.0/pkg/bin/fakeagent, and is now fake's current version" ]]
  [ "$("$I/1.1.0/pkg/bin/fakeagent")" = tree ]
  [ -x "$I/1.1.0/pkg/bin/h" ]
  [ -f "$I/1.1.0/pkg/lib/helper" ]
  [ "$(readlink "$I/current")" = 1.1.0 ]
}
