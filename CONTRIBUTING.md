# Contributing

Thank you. A few things make changes here easy to review.

- **Run `scripts/check.sh` before committing.** It runs what CI runs: syntax,
  shellcheck, shfmt (style from `.editorconfig`; fix with `shfmt -w .`), the
  Python components compile, `install.sh` in sync with its sources, the
  installer's dry run, and the bats suites (`tests/run.sh`; `AGENTS.md`
  explains the harness). The development tooling, bats included, comes from
  `environment.yml` (`mamba env create -f environment.yml`). `scripts/coverage.sh`
  reports line coverage: coverage.py (in `environment.yml`) for the addon and
  kcov (built from source — <https://github.com/SimonKagstrom/kcov>) for the
  engine.
- **A test asserts on the part of the output its rule is about** (a line, a
  block, a field), not on the whole output, where paths, temp names and times
  can match. When a test asserts an absence, run the suites once with a hostile
  temporary directory, whose name holds short needles tests use (`l1`, `l6`,
  `r9`, `login`, `EXT`, `evil`, `gnupg`) and a `.` and a `_`:

  ```sh
  mkdir -p /tmp/l1l6-r9-login-EXT-evil-gnupg.x_y
  TMPDIR=/tmp/l1l6-r9-login-EXT-evil-gnupg.x_y tests/run.sh unit
  ```

  and likewise `integration`. A test that fails there and passes with a plain
  `TMPDIR` depends on incidental text: a match, or a path's length.
- **`install.sh` is generated.** Edit `install.sh.in` or a file under
  `components/`, then run `scripts/bundle.sh` and commit the result.
- **The engine is security-sensitive.** A change to what the sandbox can see
  or reach (binds, environment, network, CA, SSH, session liveness, refusals)
  comes with a test that fails without it and, where a risk moves, an update to
  the residual-risk list in `docs/design.md`. New capabilities are opt-in.
  Verify claims about tools and proxies empirically; several surprises are
  recorded in `AGENTS.md`.
- **Profiles** are the way to support another agent; the engine should not
  need to know about it. See `docs/profiles.md`.
- **Commits**: one logical change each, an imperative subject, a body that says
  why and what was verified. If an AI agent authored the change, keep its
  `Co-Authored-By` trailer and have a human review the message.
- **Security issues**: please report them privately to the maintainer rather
  than in a public issue.

AI agents maintaining this repository should read `AGENTS.md` first.
To develop it with its own roles (`asb --init roles`), and to run the suites that
need real bwrap from inside them, see `docs/developing.md`.
