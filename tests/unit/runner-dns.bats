#!/usr/bin/env bats
# .github/actions/runner-dns/runner-dns.sh, run by ci.yml's e2e jobs: where api.github.com
# resolves to the runner itself (GitHub's egress proxy), the runner's usual resolver; anywhere
# else, nothing. getent and sudo are stubs, and the two files are the test's.

setup() {
  load "$BATS_TEST_DIRNAME/../helpers/common"
  D="$REPO_ROOT/.github/actions/runner-dns/runner-dns.sh"
  T="$BATS_TEST_TMPDIR"
  export RESOLV_CONF="$T/resolv.conf" STUB_RESOLV_CONF="$T/stub-resolv.conf"
  echo 'nameserver 127.0.0.100' >"$RESOLV_CONF"
  echo 'nameserver 127.0.0.53' >"$STUB_RESOLV_CONF"
  mkdir "$T/bin"
  # getent: the answer in $T/usual once resolv.conf is the stub file, else the one in $T/now;
  # 2, as getent, when that file is empty
  cat >"$T/bin/getent" <<X
#!/bin/bash
[[ "\$*" == "ahosts api.github.com" ]] || { echo "getent: \$*" >>"$T/calls"; exit 9; }
f="$T/now"
[[ ! "$RESOLV_CONF" -ef "$STUB_RESOLV_CONF" ]] || f="$T/usual"
[[ -s "\$f" ]] || exit 2
cat "\$f"
X
  # shellcheck disable=SC2016 # the stub's own words
  printf '#!/bin/bash\necho "sudo $*" >>"%s"\n[[ "$1" != resolvectl ]] || exit 1\nexec "$@"\n' "$T/calls" >"$T/bin/sudo"
  chmod +x "$T/bin/getent" "$T/bin/sudo"
  : >"$T/calls"
  answer usual 140.82.121.6
}
# answer WHEN ADDRESS... -- getent's lines for these, as `getent ahosts` prints them
answer() {
  local f="$T/$1" a
  shift
  : >"$f"
  for a in "$@"; do printf '%-15s STREAM api.github.com\n%-15s DGRAM  \n%-15s RAW    \n' "$a" "$a" "$a" >>"$f"; done
}
mend() { PATH="$T/bin:$PATH" run "$D"; }
unchanged() { [ ! -L "$RESOLV_CONF" ] && [ "$(cat "$RESOLV_CONF")" = 'nameserver 127.0.0.100' ]; }

@test "a loopback answer: resolv.conf becomes the stub's, and one notice has the address before and after" {
  answer now 127.0.0.2
  mend
  [ "$status" -eq 0 ]
  [ "$(readlink "$RESOLV_CONF")" = "$STUB_RESOLV_CONF" ]
  [ "${lines[0]}" = "api.github.com resolves to: 127.0.0.2" ]
  [ "$(grep -c '^::' <<<"$output")" -eq 1 ]
  [[ "$output" == *"::notice title=runner-dns::api.github.com resolved to 127.0.0.2, this runner itself; with $STUB_RESOLV_CONF it resolves to 140.82.121.6"* ]]
  [ "$(cat "$T/calls")" = "sudo cp -dpT $RESOLV_CONF $RESOLV_CONF.runner-dns
sudo ln -sf $STUB_RESOLV_CONF $RESOLV_CONF
sudo resolvectl flush-caches" ]
}

@test "::1, and a loopback address among public ones, are mended too" {
  local a
  for a in "::1" "140.82.121.6 127.0.0.2" "2606:50c0::1 ::1" "127.8.9.1 140.82.121.6"; do
    rm "$RESOLV_CONF"
    echo 'nameserver 127.0.0.100' >"$RESOLV_CONF"
    # shellcheck disable=SC2086 # the addresses of the case
    answer now $a
    mend
    [ "$status" -eq 0 ]
    [[ "$output" == *"::notice title=runner-dns::api.github.com resolved to $a, this runner itself; "* ]] || {
      echo "not mended: $a"
      false
    }
    [ -L "$RESOLV_CONF" ]
  done
}

@test "a public answer, and no answer, change nothing: the answer is printed, and nothing else" {
  local a
  # addresses that only look like loopback ones among them
  for a in 140.82.121.6 "140.82.121.6 2606:50c0:8000::153" 12.127.0.1 2606::1 ::12 ""; do
    # shellcheck disable=SC2086 # the addresses of the case
    answer now $a
    mend
    [ "$status" -eq 0 ]
    [ "$output" = "api.github.com resolves to: ${a:-(no answer)}" ]
    unchanged
    [ ! -s "$T/calls" ]
  done
}

@test "still loopback, or no answer, with the stub: a warning, exit 0, and the runner's own resolv.conf back" {
  local a
  answer now 127.0.0.2
  for a in 127.0.0.3 ""; do
    # shellcheck disable=SC2086 # the address of the case
    answer usual $a
    mend
    [ "$status" -eq 0 ]
    [ "$(grep -c '^::' <<<"$output")" -eq 1 ]
    [[ "$output" == *"::warning title=runner-dns::api.github.com resolves to 127.0.0.2, this runner itself, and to ${a:-nothing} with $STUB_RESOLV_CONF, so its own $RESOLV_CONF is back; "* ]]
    unchanged
  done
  # one that is a link comes back as that link
  echo 'nameserver 127.0.0.100' >"$T/other"
  ln -sf other "$RESOLV_CONF"
  mend
  [ "$status" -eq 0 ]
  [ "$(readlink "$RESOLV_CONF")" = other ]
}

@test "the runner's own that cannot be put back: said, exit 0" {
  answer now 127.0.0.2
  answer usual
  # shellcheck disable=SC2016 # the stub's own words
  printf '#!/bin/bash\n[[ "$1" != mv ]] || exit 1\nexec "$@"\n' >"$T/bin/sudo"
  mend
  [ "$status" -eq 0 ]
  [[ "$output" == *"::warning title=runner-dns::"*" to nothing with $STUB_RESOLV_CONF, so its own $RESOLV_CONF could not be put back; "* ]]
}

@test "no stub file: a warning, exit 0, and nothing changed" {
  answer now 127.0.0.2
  rm "$STUB_RESOLV_CONF"
  mend
  [ "$status" -eq 0 ]
  [ "$(grep -c '^::' <<<"$output")" -eq 1 ]
  [[ "$output" == *"::warning title=runner-dns::"*" and there is no $STUB_RESOLV_CONF to use instead; "* ]]
  unchanged
  [ ! -s "$T/calls" ]
}

@test "the link refused: a warning, exit 0, and nothing changed" {
  answer now 127.0.0.2
  printf '#!/bin/bash\necho "ln: Operation not permitted" >&2\nexit 1\n' >"$T/bin/sudo"
  mend
  [ "$status" -eq 0 ]
  [ "$(grep -c '^::' <<<"$output")" -eq 1 ]
  [[ "$output" == *"::warning title=runner-dns::"*" and $RESOLV_CONF could not be linked to $STUB_RESOLV_CONF; "* ]]
  unchanged
  # nor is it linked where the runner's own could not be kept
  # shellcheck disable=SC2016 # the stub's own words
  printf '#!/bin/bash\n[[ "$1" != cp ]] || exit 1\nexec "$@"\n' >"$T/bin/sudo"
  mend
  [ "$status" -eq 0 ]
  [[ "$output" == *" and $RESOLV_CONF could not be linked to $STUB_RESOLV_CONF; "* ]]
  unchanged
}

@test "ci.yml: both e2e jobs run it directly before the install, whatever the release" {
  python3 - "$REPO_ROOT/.github/workflows/ci.yml" <<'PY'
import sys, yaml
jobs = yaml.safe_load(open(sys.argv[1]))["jobs"]
for job, install in (("e2e", "tests/run.sh e2e"), ("e2e-real-systemd", "./install.sh\n")):
    steps = jobs[job]["steps"]
    [at] = [i for i, s in enumerate(steps) if install in s.get("run", "")]
    before = steps[at - 1]
    assert before.get("run") == ".github/actions/runner-dns/runner-dns.sh", (job, before)
    assert set(before) == {"name", "run"}, (job, before)  # no condition, no leave to fail
users = [j for j, v in jobs.items() if any("runner-dns" in s.get("run", "") for s in v["steps"])]
assert users == ["e2e", "e2e-real-systemd"], users
PY
}
