RULES — apply to everything below, verbatim.

- Read-only context: `~/ai/memory/projects/kpin/` (`index.md`, `status.md`,
  `specs/release.md`, `specs/cli.md`, `specs/scan.md`,
  `constraints/platform.md`, `constraints/security.md`) and
  `~/ai/memory/global/workflow.md`. Never write under `~/ai`, `~/.config/kpin`,
  `~/.kpin` or `~/.keys`.
- Write only inside `/home/tars/Projects/kpin-ci`.
- Tests: `cd /home/tars/Projects/kpin-ci && uv run pytest -q` — 156 tests, about
  4 minutes. Run once at the end if you touch anything Python.
- Do not start other agents. Do not push, tag, publish or open a PR.

# ROLE: architect

Worktree: `kpin` at `f80a0dd` (`origin/main`), branch `ci-and-badges`. Today the
repo has no `.github/` directory at all — no CI, no badges, no automation.

Ian's instruction: "approved for CI badges loop; for Windows be honest — say
Linux and mac for now, Windows untested until I test it later."

Your job is the brief for adding GitHub Actions CI and a small badge row to the
README, and nothing else.

## Facts to verify yourself before writing anything

- The suite is 156 tests and takes ~4 minutes locally. Line coverage measured
  today: **91%** of `kpin/cli.py` (1012 statements, 87 missed) — 80% is the
  project's floor. The slowness is real (Argon2 KDF rounds in every vault the
  tests create), so a naive job will be slow on a 2-core runner; say what each
  job's wall-clock budget should be.
- `uv.lock` is currently in `.gitignore`, so CI cannot use a locked sync.
- `pyproject.toml` declares `[dependency-groups] dev = ["pytest>=8.0"]` (PEP 735,
  uv-only), `requires-python = ">=3.9"`, entry point `kpin = "kpin.cli:main"`.
- The README is the artefact from the previous loop: 1,164 words with a hard
  ceiling of 1,250, and its install section already says "Linux and macOS
  validated". Check the exact wording; do not contradict it.
- The repo has no tags and no releases. Check what
  `https://img.shields.io/github/v/release/nairraf/kpin` would actually render,
  and let that decide whether a release badge belongs today.

## Frozen decisions — do not relitigate

- **D1. No Windows in the matrix.** Linux and macOS only. Windows stays
  "untested" in the README and the CI must not imply otherwise. If you think a
  job could *document* Windows status without running it, that is a README
  sentence, not a runner.
- **D2. Three jobs maximum, all required:** a `test` matrix on ubuntu-latest for
  **3.9 and 3.14** (the two versions actually verified by hand), a single macOS
  job, and a `package` job that builds the wheel + sdist, installs the wheel into
  a fresh venv and runs `init` → `add` → `run` in a temporary `HOME`, asserting
  `kpin --version`. The package job is the one that proves the shipped artefact;
  the matrix proves the source.
- **D3. Commit `uv.lock`** (drop it from `.gitignore`) and use `uv sync --locked`
  in CI. A CLI that ships should have a reproducible dev environment; an
  unlocked resolve makes CI non-deterministic and slow for no benefit. Say how
  the lock is updated (`uv lock`) and that dependabot/renovation is out of scope.
- **D4. Least privilege and blast-radius limits:** `permissions: contents: read`
  at workflow level, `concurrency` with `cancel-in-progress: true` keyed on the
  ref, `timeout-minutes` on every job, and no `pull_request_target`, no
  `secrets`, ever. The `package` job must verify **what the wheel contains**,
  not just that it installs.
- **D5. Pin third-party actions to full commit SHAs with a trailing version
  comment.** Every SHA must be *verified*, not recalled: resolve it yourself
  against the GitHub API (`curl -s https://api.github.com/repos/OWNER/REPO/git/ref/tags/TAG`,
  follow the annotated-tag deref if `object.type == "tag"`) and record the
  repo/tag → SHA mapping in the brief, plus the date you checked. A wrong SHA
  fails the build with an unhelpful error, so this is the one place in the
  workflow where guessing is unacceptable.
- **D6. Two badges today, not four:** CI (GitHub's native
  `/actions/workflows/<file>/badge.svg?branch=main`, linked to the Actions page)
  and license (shields, linked to `LICENSE`). Release and PyPI badges are added
  when the tag and the publish happen — with no tag, a release badge renders as
  "no releases". Alt text names what the badge reports ("CI status", "License"),
  never the brand alone. Row directly under the `# kpin` heading.
- **D7. Keep the README honest and inside its budget:** badges plus at most one
  clause about platform support, `wc -w` still ≤ 1,250, and the existing
  "Windows unvalidated" honesty is kept or sharpened, never softened.
- **D8. Out of scope:** CHANGELOG, SECURITY.md, CONTRIBUTING, release automation,
  PyPI publishing, coverage upload/Codecov, caching beyond what setup-uv gives,
  and any change to Python code or `pyproject.toml` beyond what D3 forces.

## Deliverable: `loop-notes/ci-and-badges/architect.md`

1. `## Context read` — each note read → what it constrained; skipped → why.
2. `## Facts verified` — the numbers you re-measured (test count, coverage,
   suite duration), the tag/release badge check, and the SHA verification table
   (`repo`, `tag`, `sha`, `checked`).
3. `## Workflow` — the file path, triggers, jobs with their matrix, steps,
   `timeout-minutes`, the exact `uv` commands, and the wheel-content assertion.
   Explain why each job exists and what it would catch that the others would not.
4. `## Badges` — the exact markdown lines to paste, the URLs, the alt text, and
   where they sit relative to the heading and the tagline.
5. `## README delta` — every line that changes, with its word-count effect.
6. `## Acceptance criteria` — numbered and testable, each quoting D1-D8. Must
   include: workflow YAML parses; every action SHA resolves to the stated tag;
   the badge URLs resolve and the CI badge reads the same status as the Actions
   page; `uv sync --locked` works from a clean clone; the wheel job asserts
   contents and runs `init`/`add`/`run`; `permissions` and `concurrency` are
   present; no `secrets`; README ≤ 1,250 words.
7. `## Non-goals` and `## Risks` — including what a pinned-but-stale action costs
   later and how the badge goes stale without anyone noticing.

Write only `loop-notes/ci-and-badges/architect.md`. No workflow file, no README
edit.
