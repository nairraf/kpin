# Architect Brief: GitHub Actions CI and README Badges

- **Worktree / branch:** `/home/tars/Projects/kpin-ci` on `ci-and-badges` (base `f80a0dd` on `origin/main`)
- **Ian's instruction:** "approved for CI badges loop; for Windows be honest — say Linux and mac for now, Windows untested until I test it later."
- **File scope for implementation:** `.github/workflows/ci.yml` (new), `.gitignore` (drop `uv.lock`), `uv.lock` (new, committed), `README.md` (badge row + platform clause). Zero changes to `kpin/`, `tests/`, or `pyproject.toml`.

---

## Context read

### Read

- `~/ai/AGENTS.md` — Global memory system rules (read-only bootstrap, never write under `~/ai`, Conventional Commits, cold-context review gate).
- `~/ai/memory/global/workflow.md` — Cross-model loop discipline (architect brief before implementation, explicit file scope, verbatim testable acceptance criteria, independent verification) and worktree boundaries.
- `~/ai/memory/projects/kpin/index.md` — Project note map; confirmed `windows-unvalidated` is an open backlog limitation, `specs/release.md` is draft, and `constraints/platform.md`, `constraints/security.md`, `specs/cli.md`, and `specs/scan.md` are active.
- `~/ai/memory/projects/kpin/status.md` — Confirmed `v0.3.0` is current, PyPI publishing is deliberately on hold (no PyPI badge), macOS was validated on Apple Silicon, `isolated_env` chdirs to the mock home for hermeticity, and Windows remains unvalidated.
- `~/ai/memory/projects/kpin/specs/release.md` — Confirmed no git tags or GitHub releases exist yet, `[dependency-groups] dev` is PEP 735 (uv-only), hand-verified wheel contents are `kpin/` + `LICENSE` only, fresh-venv `init` → `add` → `run` was hand-verified on Python 3.9 and 3.14, and version is declared in two places (`pyproject.toml` and `kpin/__init__.py` — which the `package` job asserts stay in sync without touching Python code or `pyproject.toml`).
- `~/ai/memory/projects/kpin/specs/cli.md` — CLI contract v9 (`--version`, `init`, `add attribute KEY --stdin`, `run -- CMD`, exit codes `0`/`1`/`2`, flags after positionals, no secret values on stdout) — governed the `package` job smoke-test invocations and assertions.
- `~/ai/memory/projects/kpin/specs/scan.md` — Confirmed `kpin scan` git checks operate only on local git repos (`git check-ignore`, `git ls-files`) with zero remote/credential needs, so `actions/checkout` with `persist-credentials: false` cannot break `tests/test_scan.py`.
- `~/ai/memory/projects/kpin/constraints/platform.md` — Primary targets Linux and macOS, Windows secondary/unvalidated, `pykeepass` as sole runtime dependency, `keepassxc-cli` not required at runtime (CI needs no KeePassXC system package), portable `~` paths, `python -m kpin` dev fallback.
- `~/ai/memory/projects/kpin/constraints/security.md` — Never print secret values on automated paths, never commit `.kdbx`/`.key`/`.keyx`/`.kpin`, test in isolated temp `HOME` with mock secrets — governed both `package` smoke-test isolation (`HOME` + `XDG_CONFIG_HOME` + `KPIN_CONFIG` unset + no-echo assertion) and wheel/sdist forbidden-file checks.
- Repo files inspected: `README.md`, `pyproject.toml`, `.gitignore`, `LICENSE`, `kpin/__init__.py`, `kpin/cli.py`, `tests/conftest.py`, `tests/test_init.py`, and `loop-notes/scan-default-audit/architect.md` (format reference).

### Skipped

- `~/ai/memory/projects/kpin/journal.md` and `archives/` — Historical evidence only; lower authority than active specs/constraints per `workflow.md` Authority Hierarchy and outside the task's read-only slice.
- `~/ai/memory/projects/kpin/decisions/*` (`architecture.md`, `cli-grammar.md`, `naming.md`, `password-injection-optin.md`), `specs/pykeepass.md`, `specs/run-attach.md`, `specs/run-clean-env.md`, `defects/windows-unvalidated.md`, and resolved defects — Outside the task's read-only context list; all CI, packaging, platform, and CLI requirements are already captured in the notes read above.

---

## Facts verified

All measurements and API queries were executed on **2026-12-03** from `/home/tars/Projects/kpin-ci` (`uv 0.13.9`, 2-core AMD EPYC 9V45 Linux host, CPython `3.14.9`).

### Test suite, duration, and coverage

Command run (with `COVERAGE_FILE` written outside the repo):

```bash
uv run --with coverage coverage run --source=kpin -m pytest -q
uv run --with coverage coverage report -m
```

- **Test count:** `156 passed` (0 failed, 0 skipped).
- **Duration:** `255.68s (0:04:15)` pytest wall-clock (`real 256.91s`, `user 424.48s`, `sys 26.78s`). The `user` > `real` CPU ratio confirms Argon2 KDF rounds in `pykeepass.create_database` (called by the function-scoped `mock_vault` fixture in `tests/conftest.py`) saturate both CPU cores.
- **Line coverage:**
  - `kpin/cli.py`: **91%** (`1,011` statements, `87` missed — 1-statement accounting delta vs. the prompt's `1,012`, well above the **80%** project floor).
  - `kpin/__init__.py`: **100%** (`1` statement, `0` missed).
  - `kpin/__main__.py`: **0%** (`4` statements, `4` missed — exercised as an entry point in the `package` smoke test via `python -m kpin --version`).
  - **TOTAL:** **91%** (`1,016` statements, `91` missed).
- **Wall-clock budgets for CI jobs:**
  - `test` (`ubuntu-latest`, Python 3.9 and 3.14): expect ~3–5 min (public GitHub Linux runners have 4 vCPU, or ~5–6 min on cold cache / noisy 2-core); budget **`timeout-minutes: 15`** (~3× headroom).
  - `test-macos` (`macos-latest`, Apple Silicon, Python 3.14): expect ~2–4 min + ~30–60s setup; budget **`timeout-minutes: 15`**.
  - `package` (`ubuntu-latest`, builds artefacts + 1 vault smoke test): locally measured at **~7s** for venv creation, wheel install, and `init` → `add` → `run`; expect ~30–60s in CI with cold setup; budget **`timeout-minutes: 5`**.

### Packaging, lockfile, and README state

- **`.gitignore:20`** currently ignores `uv.lock`.
- **`pyproject.toml`** declares `requires-python = ">=3.9"`, `dependencies = ["pykeepass>=4.0"]`, `[dependency-groups] dev = ["pytest>=8.0"]` (PEP 735, uv-only), `[project.scripts] kpin = "kpin.cli:main"`, and `version = "0.3.0"` (matching `kpin/__init__.py`). No changes to `pyproject.toml` are required by D3.
- **Universal lockfile & prebuilt wheel check:** `uv lock` resolves 34 packages across `<3.10`, `3.10.*`, `3.11..3.13`, `3.14.*`, and `>=3.15`. Every dependency has prebuilt wheels for both Linux `x86_64` and macOS `arm64` (no C compiler needed in CI). `uv sync --locked --dry-run` succeeds on both `--python 3.9` (`3.9.25`, 20 packages, `pytest==8.4.2`) and `--python 3.14` (`3.14.9`, 18 packages, `pytest==9.2.0`).
- **Build artefacts (`uv build`):** Produces `kpin-0.3.0.tar.gz` and `kpin-0.3.0-py3-none-any.whl`. The wheel contains exactly 9 files:
  - `kpin/__init__.py`, `kpin/__main__.py`, `kpin/cli.py`
  - `kpin-0.3.0.dist-info/{METADATA,RECORD,WHEEL,entry_points.txt,licenses/LICENSE,top_level.txt}`
- **`README.md`:** `wc -w README.md` = **1,164 words** (86 words below the 1,250-word ceiling). Line 22 currently reads:
  > `Requires Python 3.9+ and `uv` (pykeepass is installed automatically; Linux and macOS validated, Windows unvalidated).`

### Tags, releases, and badge checks

- `git tag -l` → empty; `GET /repos/nairraf/kpin/tags` → `[]`; `GET /repos/nairraf/kpin/releases` → `[]`.
- `curl -sS https://img.shields.io/github/v/release/nairraf/kpin` → HTTP 200 SVG with `aria-label="release: no releases or repo not found"` and red right panel (`#dd4343`). Confirms D6: **do not include a release badge today.**
- `curl -sS https://img.shields.io/github/license/nairraf/kpin` → HTTP 200 SVG with `aria-label="license: MIT"` (`#67ac09` green). Live and accurate today.
- `curl -sS -I https://github.com/nairraf/kpin/actions/workflows/ci.yml/badge.svg?branch=main` → HTTP 404 today (expected until `.github/workflows/ci.yml` is merged and runs on `main`).

### Third-party action SHA verification table

Resolved against `https://api.github.com/repos/<owner>/<repo>/git/ref/tags/<tag>`. Both tags returned `object.type == "commit"` directly (lightweight/commit refs, no annotated-tag deref required).

| `repo` | `tag` | `sha` | `checked` |
| --- | --- | --- | --- |
| `actions/checkout` | `v7.0.1` | `3d3c42e5aac5ba805825da76410c181273ba90b1` | `2026-12-03` |
| `astral-sh/setup-uv` | `v10.4.1` | `2a39bcff78b189a5800d31cfcf0205c7a3e8381e` | `2026-12-03` |

No `actions/setup-python` is needed: `astral-sh/setup-uv`'s `python-version` input sets `UV_PYTHON`, and `uv` downloads managed standalone CPython 3.9 and 3.14 builds natively, keeping the third-party action surface to two pinned repos.

---

## Workflow

### File path and lockfile companion changes

- **Workflow file:** `.github/workflows/ci.yml`
- **Lockfile changes (D3):**
  1. Remove line 20 (`uv.lock`) from `.gitignore`.
  2. Run `uv lock` at the repo root and commit `uv.lock`.
  3. **Updating `uv.lock` later:** Run `uv lock` (after changing `pyproject.toml`) or `uv lock --upgrade` / `uv lock --upgrade-package <pkg>` locally and open a PR so all three CI jobs validate the updated lock before merge. Dependabot and Renovate are explicitly out of scope (D3, D8).

### Triggers, permissions, and concurrency (D4)

- **Name:** `CI` (so GitHub's native badge label renders as `CI`).
- **Triggers:**
  - `push` on `branches: [main]` (keeps the `main` branch status and README badge current without double-running on feature branches that also have PRs).
  - `pull_request` (runs on every PR in the unprivileged PR context).
  - `workflow_dispatch` (allows manual re-runs on `main` without empty commits).
  - Explicitly **no** `pull_request_target` and **no** `secrets` anywhere in the workflow.
- **Permissions:** `permissions: { contents: read }` at workflow level. Every `actions/checkout` step also sets `persist-credentials: false` so `GITHUB_TOKEN` is not left in `.git/config` during test execution.
- **Concurrency:**
  ```yaml
  concurrency:
    group: ${{ github.workflow }}-${{ github.ref }}
    cancel-in-progress: true
  ```
  Keyed on `github.ref` (`refs/heads/main` for pushes to `main`, `refs/pull/<N>/merge` for PRs), so rapid pushes cancel superseded runs on the same ref without interfering across PRs or `main`.
- **Caching:** Rely solely on `astral-sh/setup-uv`'s default `enable-cache: auto` (keys on `pyproject.toml`/`uv.lock` on GitHub-hosted runners). No extra `actions/cache` steps (D8).

### Complete workflow specification

```yaml
name: CI

on:
  push:
    branches: [main]
  pull_request:
  workflow_dispatch:

permissions:
  contents: read

concurrency:
  group: ${{ github.workflow }}-${{ github.ref }}
  cancel-in-progress: true

jobs:
  test:
    name: Test (Linux, Python ${{ matrix.python-version }})
    runs-on: ubuntu-latest
    timeout-minutes: 15
    strategy:
      fail-fast: false
      matrix:
        python-version: ["3.9", "3.14"]
    steps:
      - name: Checkout
        uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
        with:
          persist-credentials: false

      - name: Set up uv
        uses: astral-sh/setup-uv@2a39bcff78b189a5800d31cfcf0205c7a3e8381e # v10.4.1
        with:
          python-version: ${{ matrix.python-version }}

      - name: Install dependencies (locked)
        run: uv sync --locked

      - name: Run pytest
        run: |
          uv run --no-sync python --version
          uv run --no-sync pytest -q

  test-macos:
    name: Test (macOS, Python 3.14)
    runs-on: macos-latest
    timeout-minutes: 15
    steps:
      - name: Checkout
        uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
        with:
          persist-credentials: false

      - name: Set up uv
        uses: astral-sh/setup-uv@2a39bcff78b189a5800d31cfcf0205c7a3e8381e # v10.4.1
        with:
          python-version: "3.14"

      - name: Install dependencies (locked)
        run: uv sync --locked

      - name: Run pytest
        run: |
          uv run --no-sync python --version
          uv run --no-sync pytest -q

  package:
    name: Build & verify wheel
    runs-on: ubuntu-latest
    timeout-minutes: 5
    steps:
      - name: Checkout
        uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
        with:
          persist-credentials: false

      - name: Set up uv
        uses: astral-sh/setup-uv@2a39bcff78b189a5800d31cfcf0205c7a3e8381e # v10.4.1
        with:
          python-version: "3.14"

      - name: Build sdist and wheel
        run: uv build

      - name: Verify wheel and sdist contents
        run: |
          uv run --no-project python - <<'PY'
          import ast
          import pathlib
          import tarfile
          import tomllib
          import zipfile

          with open("pyproject.toml", "rb") as f:
              version = tomllib.load(f)["project"]["version"]

          dist = pathlib.Path("dist")
          wheels = sorted(dist.glob("*.whl"))
          sdists = sorted(dist.glob("*.tar.gz"))
          assert len(wheels) == 1, f"Expected 1 wheel, found {wheels}"
          assert len(sdists) == 1, f"Expected 1 sdist, found {sdists}"

          whl = wheels[0]
          sdist = sdists[0]
          expected_whl = f"kpin-{version}-py3-none-any.whl"
          assert whl.name == expected_whl, f"Expected {expected_whl}, got {whl.name}"

          dist_info = f"kpin-{version}.dist-info/"
          required_members = {
              "kpin/__init__.py",
              "kpin/__main__.py",
              "kpin/cli.py",
              f"{dist_info}METADATA",
              f"{dist_info}WHEEL",
              f"{dist_info}RECORD",
              f"{dist_info}entry_points.txt",
              f"{dist_info}licenses/LICENSE",
          }

          with zipfile.ZipFile(whl) as zf:
              names = set(zf.namelist())
              missing = required_members - names
              assert not missing, f"Wheel missing required files: {sorted(missing)}"

              for name in sorted(names):
                  in_pkg = name.startswith("kpin/") and name.endswith(".py") and "__pycache__" not in name
                  in_info = name.startswith(dist_info)
                  assert in_pkg or in_info, f"Unexpected member in wheel: {name}"

              # Verify kpin/__init__.py __version__ matches pyproject.toml
              init_src = zf.read("kpin/__init__.py").decode("utf-8")
              init_ver = None
              for node in ast.parse(init_src).body:
                  if isinstance(node, ast.Assign):
                      for target in node.targets:
                          if isinstance(target, ast.Name) and target.id == "__version__":
                              init_ver = ast.literal_eval(node.value)
              assert init_ver == version, f"Version drift: pyproject={version!r}, __init__={init_ver!r}"

              # Verify console_scripts entry point and runtime dependency
              entry_points = zf.read(f"{dist_info}entry_points.txt").decode("utf-8")
              assert "kpin = kpin.cli:main" in entry_points, f"Missing console script: {entry_points}"
              metadata = zf.read(f"{dist_info}METADATA").decode("utf-8")
              assert "Requires-Dist: pykeepass>=4.0" in metadata, "Missing pykeepass>=4.0 dependency in METADATA"

          forbidden_parts = {".agents", "AGENTS.md", ".kpin", "loop-notes", ".git", ".venv"}
          forbidden_suffixes = (".kdbx", ".key", ".keyx")
          with tarfile.open(sdist, "r:gz") as tf:
              for member in tf.getnames():
                  parts = pathlib.PurePosixPath(member).parts
                  base = parts[-1] if parts else ""
                  assert not (forbidden_parts & set(parts)), f"Forbidden path in sdist: {member}"
                  assert not base.endswith(forbidden_suffixes), f"Forbidden secret file in sdist: {member}"
                  assert base != ".env" and not base.startswith(".env."), f"Forbidden .env in sdist: {member}"

          print(f"Verified wheel ({len(names)} files) and sdist cleanly for kpin {version}")
          PY

      - name: Smoke-test installed wheel in fresh venv and temp HOME
        run: |
          set -euo pipefail
          EXPECTED_VERSION="$(uv run --no-project python -c 'import tomllib; print(tomllib.load(open("pyproject.toml", "rb"))["project"]["version"])')"
          WHEEL_PATH="$(realpath dist/kpin-*.whl)"
          SMOKE="$(mktemp -d)"
          trap 'rm -rf "$SMOKE"' EXIT

          mkdir -p "$SMOKE/home" "$SMOKE/proj"
          uv venv "$SMOKE/venv" --python 3.14
          uv pip install --python "$SMOKE/venv/bin/python" "$WHEEL_PATH"

          cd "$SMOKE/proj"
          export HOME="$SMOKE/home"
          export XDG_CONFIG_HOME="$SMOKE/home/.config"
          unset KPIN_CONFIG

          CLI_VER="$("$SMOKE/venv/bin/kpin" --version)"
          test "$CLI_VER" = "kpin $EXPECTED_VERSION"
          MOD_VER="$("$SMOKE/venv/bin/python" -m kpin --version)"
          test "$MOD_VER" = "kpin $EXPECTED_VERSION"

          "$SMOKE/venv/bin/kpin" init --project smoke
          test -f "$SMOKE/proj/.kpin"
          test -f "$SMOKE/home/.kpin/smoke.kdbx"
          test -f "$SMOKE/home/.keys/smoke.key"
          "$SMOKE/venv/bin/python" -c 'import os, pathlib; mode = pathlib.Path(os.environ["HOME"], ".keys", "smoke.key").stat().st_mode & 0o777; assert mode == 0o600, oct(mode)'

          ADD_OUT="$(printf %s "smoke-secret-value" | "$SMOKE/venv/bin/kpin" add attribute SMOKE_KEY --stdin)"
          case "$ADD_OUT" in
            *"Added SMOKE_KEY"*) ;;
            *) echo "Unexpected add output: $ADD_OUT"; exit 1 ;;
          esac
          case "$ADD_OUT" in
            *"smoke-secret-value"*) echo "Secret value leaked to stdout!"; exit 1 ;;
          esac

          RUN_OUT="$("$SMOKE/venv/bin/kpin" run -- "$SMOKE/venv/bin/python" -c 'import os; assert os.environ.get("SMOKE_KEY") == "smoke-secret-value"; print("INJECT_OK")')"
          test "$RUN_OUT" = "INJECT_OK"
```

### Why each job exists (non-overlapping fault coverage)

| Job | What it proves | What it catches that the other two do not |
| --- | --- | --- |
| `test` (Linux `3.9` + `3.14`) | Source tree passes all 156 unit/integration tests at both ends of `requires-python = ">=3.9"` with locked deps | Python 3.9 stdlib incompatibilities (e.g., `Path.exists()` `PermissionError` before 3.10, `tomli` / `exceptiongroup` backport paths, `pytest 8.x` vs `9.x` splits) and Linux `x86_64` lockfile/wheel regressions. `fail-fast: false` ensures a 3.9 failure never hides 3.14 results. |
| `test-macos` (macOS `3.14`) | Source tree passes all 156 tests on Apple Silicon Darwin with locked deps | Darwin-specific path/symlink issues (`/var` → `/private/var` tempdirs, `/Users/<user>` portable-path fallback), macOS `arm64` native wheels (`argon2-cffi-bindings`, `lxml`, `pycryptodomex`), and macOS filesystem/permission nuances without paying for a redundant 3.9 matrix leg on macOS runners. |
| `package` (Linux `3.14`) | Built wheel + sdist are clean, metadata/entry points are intact, and the installed wheel works outside the repo | Broken `[tool.setuptools]` packaging, missing files (`__main__.py`, `LICENSE`), accidental inclusion of `tests/`, `loop-notes/`, `.agents/`, `.kpin`, or `*.kdbx`/`*.key` in the wheel or sdist, `pyproject.toml` vs `kpin/__init__.py` version drift, broken `kpin = kpin.cli:main` console script, or missing runtime dependencies — all of which `test` and `test-macos` can miss because `pyproject.toml` sets `pythonpath = ["."]` and runs in the source tree. |

---

## Badges

### Exact markdown lines to paste

```markdown
[![CI status](https://github.com/nairraf/kpin/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/nairraf/kpin/actions/workflows/ci.yml)
[![License](https://img.shields.io/github/license/nairraf/kpin)](LICENSE)
```

### Details and placement (D6)

| Badge | Alt text | Image URL | Link target |
| --- | --- | --- | --- |
| CI | `CI status` | `https://github.com/nairraf/kpin/actions/workflows/ci.yml/badge.svg?branch=main` | `https://github.com/nairraf/kpin/actions/workflows/ci.yml` |
| License | `License` | `https://img.shields.io/github/license/nairraf/kpin` | `LICENSE` |

- **Placement:** Directly under the `# kpin` heading and immediately above the tagline, separated by one blank line above and one blank line below. Consecutive lines without a blank line render side-by-side in a single horizontal row on GitHub while keeping diffs clean:

```markdown
# kpin

[![CI status](https://github.com/nairraf/kpin/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/nairraf/kpin/actions/workflows/ci.yml)
[![License](https://img.shields.io/github/license/nairraf/kpin)](LICENSE)

Inject secrets from a KeePass (KDBX) vault into dev commands — without printing them to stdout.
```

- **Why two badges, not four:** Verified on 2026-12-03 that `nairraf/kpin` has zero tags and zero releases (`release: no releases or repo not found` in red), and PyPI publishing is on hold (`specs/release.md`). Release and PyPI badges belong in the future tag/publish change, never as broken placeholders today.

---

## README delta

Only **two** locations in `README.md` change; every other line stays untouched.

### Change 1 — Insert badge row under `# kpin` (lines 1–3)

Before:

```markdown
# kpin

Inject secrets from a KeePass (KDBX) vault into dev commands — without printing them to stdout.
```

After:

```markdown
# kpin

[![CI status](https://github.com/nairraf/kpin/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/nairraf/kpin/actions/workflows/ci.yml)
[![License](https://img.shields.io/github/license/nairraf/kpin)](LICENSE)

Inject secrets from a KeePass (KDBX) vault into dev commands — without printing them to stdout.
```

- **Word-count effect (`wc -w`):** `+3` words (`[![CI`, `status](...)](...)`, `[![License](...)](LICENSE)`).

### Change 2 — Sharpen platform clause in `## Install` (line 22)

Before:

```markdown
Requires Python 3.9+ and `uv` (pykeepass is installed automatically; Linux and macOS validated, Windows unvalidated). No GUI is needed: the vault is a standard KDBX 4 file, so any KeePass-compatible client opens it (KeePassXC, KeePass 2.x, MacPass, KeePassDX, Strongbox).
```

After:

```markdown
Requires Python 3.9+ and `uv` (pykeepass is installed automatically; Linux and macOS tested in CI, Windows untested). No GUI is needed: the vault is a standard KDBX 4 file, so any KeePass-compatible client opens it (KeePassXC, KeePass 2.x, MacPass, KeePassDX, Strongbox).
```

- **Word-count effect (`wc -w`):** `+2` words (`Linux and macOS validated, Windows unvalidated).` [6 words] → `Linux and macOS tested in CI, Windows untested).` [8 words]).
- **Honesty check (D1, D7):** Preserves and sharpens the Windows disclaimer using Ian's exact framing ("Linux and macOS tested in CI, Windows untested"); does not soften or contradict existing install wording.

### Total README word-count budget

| Measurement | Words |
| --- | --- |
| Baseline (`f80a0dd`, verified) | `1,164` |
| Change 1 (badge row) | `+3` |
| Change 2 (platform clause) | `+2` |
| **Projected total** | **`1,169`** (`≤ 1,250`, **81 words** headroom) |

---

## Acceptance criteria

Every criterion is directly testable and tied to frozen decisions **D1–D8**.

1. **Valid workflow YAML at expected path (D2, D4):** `.github/workflows/ci.yml` exists and parses cleanly with a YAML parser (`uv run --with pyyaml python -c 'import yaml; yaml.safe_load(open(".github/workflows/ci.yml"))'`).
2. **Three jobs max, Linux + macOS only, no Windows (D1, D2):** `.github/workflows/ci.yml` defines exactly three jobs (`test` on `ubuntu-latest` with `python-version: ["3.9", "3.14"]` and `fail-fast: false`; `test-macos` on `macos-latest`; `package` on `ubuntu-latest`), with zero Windows runners, matrices, or placeholder jobs.
3. **All third-party actions pinned to verified full SHAs (D5):** Every `uses:` entry in `.github/workflows/ci.yml` uses a 40-character commit SHA followed by a `# vX.Y.Z` tag comment, and resolving `GET https://api.github.com/repos/<owner>/<repo>/git/ref/tags/<tag>` (following annotated-tag derefs if `object.type == "tag"`) returns that exact SHA (`actions/checkout@v7.0.1` → `3d3c42e5aac5ba805825da76410c181273ba90b1`; `astral-sh/setup-uv@v10.4.1` → `2a39bcff78b189a5800d31cfcf0205c7a3e8381e`).
4. **Least privilege and blast-radius controls (D4):** Workflow defines top-level `permissions: { contents: read }` and `concurrency` with `cancel-in-progress: true` keyed on `${{ github.ref }}`; every job declares `timeout-minutes` (`15`, `15`, `5`); every `actions/checkout` sets `persist-credentials: false`; workflow contains zero occurrences of `pull_request_target` and zero references to `secrets`.
5. **Committed lockfile works from a clean clone (D3):** `uv.lock` is removed from `.gitignore` and committed; copying the tracked tree into a clean temp directory (`git archive HEAD | tar -x -C "$TMP"`) and running `uv sync --locked` succeeds with exit `0` on both Python 3.9 and 3.14 without modifying `uv.lock`.
6. **Wheel content assertion and isolated smoke test pass (D2, D4):** Running the `package` job's exact steps locally (`uv build`, wheel/sdist content check, fresh venv outside the checkout, temp `HOME`/`XDG_CONFIG_HOME` with `KPIN_CONFIG` unset) succeeds with exit `0`: asserts wheel contains only `kpin/*.py` and `dist-info/` (including `licenses/LICENSE`, `entry_points.txt` with `kpin = kpin.cli:main`, `METADATA` with `Requires-Dist: pykeepass>=4.0`, and matching `__version__`), asserts sdist contains no forbidden secret/agent/note files, and passes `kpin --version`, `python -m kpin --version`, `kpin init`, `kpin add attribute ... --stdin` (no value echo), and `kpin run` (verifying child env injection).
7. **Two honest badges and README within budget (D1, D6, D7):** `README.md` has the exact two-badge row (`CI status` native GitHub workflow badge for `ci.yml?branch=main` linked to `actions/workflows/ci.yml`; `License` shields badge linked to `LICENSE`) directly under `# kpin`, no release or PyPI badges, honest platform wording ("Linux and macOS tested in CI, Windows untested"), and `wc -w README.md` ≤ `1,250` (expected `1,169`).
8. **Badge URL resolution and status parity (D6):** `https://img.shields.io/github/license/nairraf/kpin` returns HTTP 200 SVG reporting `MIT` and `LICENSE` exists at repo root. Once the PR is merged to `main` and the first `CI` workflow run finishes on `main`, `https://github.com/nairraf/kpin/actions/workflows/ci.yml/badge.svg?branch=main` returns HTTP 200 SVG whose status text matches `https://github.com/nairraf/kpin/actions/workflows/ci.yml`.
9. **Strict file scope (D3, D8):** Excluding `loop-notes/ci-and-badges/*`, `git diff --name-only f80a0dd..HEAD` contains **only** `.github/workflows/ci.yml`, `.gitignore`, `uv.lock`, and `README.md`. Zero edits to `kpin/`, `tests/`, or `pyproject.toml`, and no `CHANGELOG`, `SECURITY.md`, `CONTRIBUTING`, release/PyPI workflows, Codecov config, or extra cache actions.

---

## Non-goals

- **Windows CI runner or Windows compatibility claims (D1):** Deferred until Ian manually tests on Windows.
- **Release and PyPI badges (D6):** Deferred until the first git tag/GitHub release and PyPI publish occur.
- **Release/publish automation and dependency bots (D3, D8):** No release workflow, no PyPI publish workflow, no Dependabot or Renovate config.
- **Repo boilerplate files (D8):** No `CHANGELOG.md`, `SECURITY.md`, or `CONTRIBUTING.md`.
- **Coverage reporting / Codecov / coverage gates (D8):** Local coverage is 91% (floor 80%); adding coverage instrumentation/upload to CI is out of scope.
- **Extra caching (D8):** No `actions/cache` or managed-Python caching beyond `astral-sh/setup-uv`'s built-in `enable-cache: auto`.
- **Code or metadata refactors (D8):** Zero changes to `kpin/*.py`, `tests/*.py`, or `pyproject.toml` (e.g., `dynamic = ["version"]`, Python 3.14 classifier, `[project.optional-dependencies]`, or test speedups remain separate future work).

---

## Risks

1. **Pinned-but-stale third-party actions (maintenance cost later):** SHA pinning blocks mutable-tag supply-chain attacks, **but** with Dependabot/Renovate excluded (D3, D8), pinned SHAs never advance on their own. Over months, runner runtime deprecations (e.g., future `node24` retirement), GitHub cache API v2/v3 changes, or `uv` download-mirror changes will eventually break un-bumped pins abruptly rather than gradually, and bug/security fixes in `actions/checkout` or `astral-sh/setup-uv` will not arrive automatically. *Mitigation:* Keeping the tag comment and check date in the workflow/brief makes periodic manual refreshes (e.g., before each release) a 2-minute API lookup.
2. **Silent CI badge staleness:** GitHub's native `/badge.svg?branch=main` only displays the outcome of the **last completed run on `main`**, and this workflow intentionally omits a `schedule` trigger. If `main` receives no commits for months, the badge stays green (`passing`) even if a rolling `ubuntu-latest`/`macos-latest` runner image upgrade, a new `uv` release, or a broken upstream `pykeepass` release on PyPI has silently broken installs. Separately, renaming `.github/workflows/ci.yml` without updating `README.md` silently degrades the badge to `no status`/404 with no automated check catching it. *Mitigation:* `workflow_dispatch` lets Ian re-run CI on `main` on demand (e.g., before tagging a release), and the workflow filename `ci.yml` should stay fixed.
3. **Test suite duration growth (Argon2 KDF cost):** Every test using `mock_vault` pays real Argon2 KDF cost (~4m15s for 156 tests on 2 cores, ~1.6s/test). Doubling the suite later could push CI near the 15-minute job timeout; conversely, a bug causing an interactive stdin hang burns the full 15 minutes before failing. *Mitigation:* `timeout-minutes: 15` bounds hangs while giving ~3× headroom today; if the suite grows substantially, test-only KDF tuning can be tackled in a dedicated follow-up.
4. **Live-PyPI drift in `package` vs. locked `test` jobs:** `package` installs `dist/kpin-*.whl` via `uv pip install` against live PyPI (mirroring real `uv tool install` users), whereas `test` and `test-macos` use `uv sync --locked`. An incompatible upstream `pykeepass` release on PyPI could fail `package` while `test` stays green. That divergence is a feature (early warning before users hit it), but could surprise someone expecting `uv.lock` to insulate every job.
5. **Pre-merge 404 on the native CI badge:** Until `.github/workflows/ci.yml` is merged to `main` and runs once on `main`, `https://github.com/nairraf/kpin/actions/workflows/ci.yml/badge.svg?branch=main` returns HTTP 404 (verified on 2026-12-03). PR reviewers should expect that 404 on the feature branch and verify AC #8 right after merge.
6. **Relative `LICENSE` link on future PyPI rendering:** `[![License](...)](LICENSE)` works on GitHub and in checkouts (D6), but when `README.md` is eventually rendered on PyPI, relative links do not resolve; the PyPI-publish PR should switch the link target to `https://github.com/nairraf/kpin/blob/main/LICENSE` if needed.
