# Cold Review: GitHub Actions CI and README Badges

- **Worktree / commits reviewed:** `/home/tars/Projects/kpin-ci` on `ci-and-badges` (`f80a0dd..7c14203`)
- **Brief:** `loop-notes/ci-and-badges/architect.md`
- **Implementer report (`loop-notes/ci-and-badges/coder.md`):** not read (cold review)

## Findings

1. `README.md:4` — **LOW** — License badge alt text (`[![License](...)](LICENSE)`) names the category rather than the result (`MIT` / `License: MIT`), although it matches `loop-notes/ci-and-badges/architect.md:333` and Acceptance Criterion #7 verbatim — Optional: change alt text to `License: MIT` (or `MIT License`) if plain-text/screen-reader fallback should state the license result directly.

Summary across the 6 attack areas (`0 HIGH`, `0 MEDIUM`, `1 LOW`):

1. **Workflow execution on GitHub:**
   - `.github/workflows/ci.yml` parses cleanly as YAML (`test`, `test-macos`, `package`).
   - Verified `action.yml` at the pinned SHAs: `actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1` (`node24`) supports `persist-credentials`, and `astral-sh/setup-uv@2a39bcff78b189a5800d31cfcf0205c7a3e8381e` (`node24`) supports `python-version` (sets `UV_PYTHON`) and `enable-cache: auto`.
   - Replayed `test` (`uv sync --locked`, `uv run --no-sync python --version`, `uv run --no-sync pytest -q`) in clean `git archive HEAD` copies on Linux: Python `3.9.25` passed (`156 passed in 258.24s`), Python `3.14.9` passed (`156 passed in 254.36s`), and `uv lock --check` exited `0`.
   - Replayed `package` verbatim in a clean `git archive HEAD` copy (`uv build`, heredoc wheel/sdist verification, and fresh-venv smoke test under temp `HOME`/`XDG_CONFIG_HOME` with `KPIN_CONFIG` unset): all assertions and CLI/module checks exited `0`.
   - `test-macos` (`macos-latest`, Python `3.14`) cannot execute on this Linux host (**UNTESTABLE** locally); inspected `uv.lock` statically and confirmed every third-party package (all 33 non-`kpin` packages) includes `arm64`/`universal2` or `none-any` wheels.
2. **Supply chain:**
   - All 6 `uses:` entries (`.github/workflows/ci.yml:27,32,50,55,73,78`) pin 40-hex commit SHAs with tag comments (`# v7.0.1` and `# v10.4.1`).
   - Re-resolved both against `https://api.github.com/repos/<owner>/<repo>/git/ref/tags/<tag>`: both returned `object.type == "commit"` directly with exact SHA matches (`3d3c42e5aac5ba805825da76410c181273ba90b1` and `2a39bcff78b189a5800d31cfcf0205c7a3e8381e`).
   - Zero unpinned `uses:`, zero `docker://`, zero `secrets`, and zero `pull_request_target`.
3. **Least privilege and blast radius:**
   - Workflow sets top-level `permissions: { contents: read }` (`.github/workflows/ci.yml:9-10`), `concurrency` keyed on `${{ github.workflow }}-${{ github.ref }}` with `cancel-in-progress: true` (`:12-14`), `timeout-minutes` on every job (`15`, `15`, `5` at `:20,47,70`), and `persist-credentials: false` on every checkout (`:29,52,75`).
   - Triggers (`push` on `main`, `pull_request`, `workflow_dispatch`) cannot execute untrusted fork PR code in a privileged context.
4. **Proof vs. failure modes:**
   - **Broken wheel:** Caught by `required_members` (`.github/workflows/ci.yml:109-123`), wheel allowlist (`:125-128`), `entry_points.txt` / `METADATA` checks (`:141-144`), and fresh-venv smoke test (`:168-197`, running outside the repo tree so `pythonpath = ["."]` cannot mask packaging defects).
   - **Version mismatch (`pyproject.toml` vs `kpin/__init__.py`):** Caught by AST literal check on `kpin/__init__.py` inside the wheel (`:131-138`; `ast.AnnAssign` or non-literal expressions also fail safely because `init_ver` stays `None` or `literal_eval` raises) and by `kpin --version` / `python -m kpin --version` against `EXPECTED_VERSION` (`:176-179`).
   - **Missing `LICENSE`:** Caught in the wheel by `f"{dist_info}licenses/LICENSE"` in `required_members` (`:117,123`) and indirectly by `uv build` (wheel built from sdist). Not directly checked in the sdist `tarfile` loop.
   - **Leaked `.kdbx`/`.key` (or `.agents`/`.kpin`/`loop-notes`/`.env`):** Caught in the sdist by `forbidden_parts` / `forbidden_suffixes` / `.env` checks (`:146-154`) and in the wheel by the `kpin/*.py` + `dist-info/` allowlist (`:125-128`).
   - **Thought experiments:** Adding a legitimate `kpin/extra.py` passes `in_pkg` (`:126`), though a misplaced `kpin/tests/foo.py` inside `kpin/` would also pass `startswith("kpin/")` and an omitted `kpin/extra.py` would only fail if imported on the smoke-test path. Packaging `tests/` as a top-level package into the wheel fails at `:128` (`Unexpected member in wheel: tests/...`).
5. **Honesty:**
   - No Windows runner or Windows claim (`.github/workflows/ci.yml` runs only `ubuntu-latest` and `macos-latest`; `README.md:25` states `Linux and macOS tested in CI, Windows untested`).
   - No release or PyPI badges while zero git tags / GitHub releases exist (`git tag -l` empty; `/tags` and `/releases` both `[]`).
   - Badge links point to proof, not repo home: CI badge links to `https://github.com/nairraf/kpin/actions/workflows/ci.yml` (HTTP 200), License badge links to `LICENSE` (exists at repo root).
   - `README.md` is `1,169` words (`<= 1,250`). Alt text `CI status` is appropriate for a dynamic badge; `License` is noted above as **LOW**.
6. **Scope:**
   - Implementation commit `4534d31` touches strictly `.github/workflows/ci.yml`, `.gitignore`, `uv.lock`, and `README.md`.
   - `git diff --name-only f80a0dd..HEAD` adds only those 4 files plus `loop-notes/ci-and-badges/*` loop coordination artifacts (matching `loop-notes/` convention already present in `f80a0dd`). Zero changes to `kpin/`, `tests/`, or `pyproject.toml`; working tree is clean (`git status --porcelain` empty prior to writing this review).

## Acceptance criteria

1. **Valid workflow YAML at expected path (D2, D4):** **PASS**
   - Deciding command:
     ```text
     $ uv run --with pyyaml python -c 'import yaml; data = yaml.safe_load(open("/home/tars/Projects/kpin-ci/.github/workflows/ci.yml")); print("YAML OK, jobs:", list(data["jobs"].keys()))'
     YAML OK, jobs: ['test', 'test-macos', 'package']
     ```
2. **Three jobs max, Linux + macOS only, no Windows (D1, D2):** **PASS** (structure verified) / **UNTESTABLE** (GitHub Actions runner execution)
   - Deciding inspection: `.github/workflows/ci.yml:16-197` defines exactly `test` (`ubuntu-latest`, `matrix.python-version: ["3.9", "3.14"]`, `fail-fast: false`), `test-macos` (`macos-latest`, `"3.14"`), and `package` (`ubuntu-latest`, `"3.14"`), with no Windows runners.
   - Local Linux replay of `test` in clean `git archive HEAD` copies:
     - `UV_PYTHON="3.9" uv sync --locked && uv run --no-sync python --version && uv run --no-sync pytest -q` -> `Python 3.9.25` / `156 passed in 258.24s (0:04:18)` (exit `0`).
     - `UV_PYTHON="3.14" uv sync --locked && uv run --no-sync python --version && uv run --no-sync pytest -q` -> `Python 3.14.9` / `156 passed in 254.36s (0:04:14)` (exit `0`).
   - `test-macos` on `macos-latest`: **UNTESTABLE** on Linux host (no macOS runner here).
3. **All third-party actions pinned to verified full SHAs (D5):** **PASS**
   - Deciding API resolution (`2026-12-03`):
     ```text
     actions/checkout@v7.0.1: commit 3d3c42e5aac5ba805825da76410c181273ba90b1
     astral-sh/setup-uv@v10.4.1: commit 2a39bcff78b189a5800d31cfcf0205c7a3e8381e
     ```
   - Matches all 6 `uses:` lines in `.github/workflows/ci.yml:27,32,50,55,73,78`, with zero unpinned actions, zero `docker://`, and verified `action.yml` inputs (`persist-credentials`, `python-version`).
4. **Least privilege and blast-radius controls (D4):** **PASS**
   - Verified in `.github/workflows/ci.yml`: `permissions: contents: read` (`:9-10`), `concurrency` with `group: ${{ github.workflow }}-${{ github.ref }}` and `cancel-in-progress: true` (`:12-14`), `timeout-minutes` on all 3 jobs (`15`, `15`, `5` at `:20,47,70`), `persist-credentials: false` on all 3 checkouts (`:29,52,75`), and zero `pull_request_target` or `secrets`.
5. **Committed lockfile works from a clean clone (D3):** **PASS**
   - `.gitignore:20` drops `uv.lock`; `uv.lock` is tracked at `HEAD`.
   - Deciding commands in clean `git archive HEAD | tar -x -C "$TMP"` copies:
     - `uv lock --check` -> `Resolved 34 packages in 1ms` (exit `0`).
     - `UV_PYTHON=3.9 uv sync --locked` -> `Installed 20 packages` (exit `0`).
     - `UV_PYTHON=3.14 uv sync --locked` -> `Installed 18 packages` (exit `0`).
6. **Wheel content assertion and isolated smoke test pass (D2, D4):** **PASS**
   - Deciding command: verbatim replay of `.github/workflows/ci.yml:83-197` in clean `git archive HEAD | tar -x -C "$TMP"` copy:
     ```text
     Successfully built dist/kpin-0.3.0.tar.gz
     Successfully built dist/kpin-0.3.0-py3-none-any.whl
     Verified wheel (9 files) and sdist cleanly for kpin 0.3.0
     SMOKE TEST PASSED
     ```
     (exit `0`; verified `kpin --version`, `python -m kpin --version`, `kpin init --project smoke`, `.kpin`/`.kdbx`/`.key` creation, `0600` keyfile permissions, `add attribute SMOKE_KEY --stdin` without secret echo, and `kpin run` env injection).
7. **Two honest badges and README within budget (D1, D6, D7):** **PASS** (with `LOW` note on License alt text above)
   - Deciding commands:
     - `wc -w /home/tars/Projects/kpin-ci/README.md` -> `1169 /home/tars/Projects/kpin-ci/README.md` (`<= 1,250`).
     - `git -C /home/tars/Projects/kpin-ci tag -l` -> empty; `GET /repos/nairraf/kpin/tags` -> `200 []`; `GET /repos/nairraf/kpin/releases` -> `200 []`.
     - `README.md:3-4` contains only the CI status badge and License badge; `README.md:25` preserves `Linux and macOS tested in CI, Windows untested`.
8. **Badge URL resolution and status parity (D6):** **PARTIAL / UNTESTABLE** (post-merge CI run required)
   - `https://img.shields.io/github/license/nairraf/kpin` -> HTTP 200 SVG (`aria-label="license: MIT"`); `LICENSE` exists at repo root (`PASS`).
   - `https://github.com/nairraf/kpin/actions/workflows/ci.yml` -> HTTP 200 (`PASS`).
   - `https://github.com/nairraf/kpin/actions/workflows/ci.yml/badge.svg?branch=main` -> HTTP 200 SVG (`<title>CI - no status</title>`), because no workflow run has completed on `main` yet (**UNTESTABLE** for live `passing` parity until merged to `main` and the first `CI` run finishes).
9. **Strict file scope (D3, D8):** **PASS**
   - Deciding commands:
     - `git -C /home/tars/Projects/kpin-ci show --stat 4534d31` -> only `.github/workflows/ci.yml`, `.gitignore`, `README.md`, `uv.lock`.
     - `git -C /home/tars/Projects/kpin-ci diff f80a0dd..HEAD -- kpin/ tests/ pyproject.toml` -> empty.
     - `git -C /home/tars/Projects/kpin-ci diff --name-only f80a0dd..HEAD` -> those 4 files plus `loop-notes/ci-and-badges/*`.

## Tests that cannot fail

1. **Hosted GitHub Actions integration (UNTESTABLE locally):** Real runner behavior on `ubuntu-latest` and `macos-latest` — `astral-sh/setup-uv` downloading standalone CPython `3.9`/`3.14` and managing GitHub Actions cache (`enable-cache: auto`), Darwin-specific paths/wheels in `test-macos`, and live `ci.yml/badge.svg?branch=main` status parity after merge — cannot fail locally and can only be proven on GitHub after PR/merge.
2. **Files inside `dist-info/` in the wheel (`.github/workflows/ci.yml:127`):** `in_info = name.startswith(dist_info)` accepts any file path under `kpin-<version>.dist-info/`. If a stray or secret file were ever placed inside `dist-info/` (e.g., via `license-files`), the wheel check would still pass.
3. **Subpackages or test modules placed under `kpin/` (`.github/workflows/ci.yml:126`):** `name.startswith("kpin/") and name.endswith(".py")` allows nested files like `kpin/tests/test_foo.py`, and `required_members` only names `__init__.py`, `__main__.py`, and `cli.py` so a newly added module omitted from the wheel would pass unless imported during the smoke test.
4. **Non-smoke-tested CLI commands from the built wheel (`.github/workflows/ci.yml:176-197`):** The wheel smoke test exercises `--version`, `init`, `add attribute --stdin`, and `run`, but not `list`, `get`, `rm`, `mv`, `validate`, `scan`, or `config` from the installed wheel, nor does it run on Python `3.9` or macOS (where `kpin/__main__.py` — 0% covered by `pytest` — is also never executed).
5. **Case-variant secret suffixes and required sdist files (`.github/workflows/ci.yml:147-154`):** `base.endswith((".kdbx", ".key", ".keyx"))` is case-sensitive (e.g., `vault.KDBX` would pass the sdist loop), and the sdist loop checks no required files directly (relying on `uv build` building the wheel from the sdist).
6. **`entry_points.txt` substring match (`.github/workflows/ci.yml:142`):** `"kpin = kpin.cli:main" in entry_points` is a substring match that would pass `kpin = kpin.cli:main2` if not caught downstream by running `$SMOKE/venv/bin/kpin --version` (`:176`).

## Verdict

**APPROVE** — `0 HIGH`, `0 MEDIUM`, `1 LOW`.
