RULES — apply to everything below, verbatim.

- Read-only context: `~/ai/memory/projects/kpin/` (`index.md`, `status.md`,
  `specs/release.md`, `specs/cli.md`, `constraints/platform.md`,
  `constraints/security.md`) and `~/ai/memory/global/workflow.md`. Never write
  under `~/ai`, `~/.config/kpin`, `~/.kpin` or `~/.keys`.
- Write only inside `/home/tars/Projects/kpin-ci`. Scope: `.github/workflows/ci.yml`
  (new), `.gitignore`, `uv.lock` (new), `README.md`. Nothing else.
- Do not start other agents. **Do not push, tag or open a PR** — the requester
  pushes so the workflow can be observed running.
- Any kpin command you run needs a throwaway `HOME=$(mktemp -d)`.

# ROLE: implementer

Read `loop-notes/ci-and-badges/architect.md`. It is adjudicated and its two
pinned action SHAs have been independently re-verified against the GitHub API, as
have the wheel's nine members. Follow it exactly: three jobs (`test` on ubuntu for
3.9 + 3.14, `test-macos` on 3.14, `package`), `permissions: contents: read`,
`concurrency` with `cancel-in-progress`, `timeout-minutes` on every job,
`persist-credentials: false`, SHA-pinned `uses:` with tag comments, the committed
`uv.lock` removed from `.gitignore`, `uv sync --locked` in CI, the wheel/sdist
content assertions, the fresh-venv smoke test, and the two badges with their alt
text and link targets.

## Constraints you must not "improve"

- No Windows runner, no release/PyPI badge, no Codecov, no extra `actions/cache`,
  no `CHANGELOG`/`SECURITY`/`CONTRIBUTING` files, no `pull_request_target`, no
  `secrets` anywhere.
- Do not touch `kpin/`, `tests/` or `pyproject.toml`. If a check fails because of
  a real code bug, **report it — do not fix the code**.
- Only two badge entries. `README.md` must stay ≤ 1,250 words after the edits
  (expected 1,169) and the Windows disclaimer must survive ("Linux and macOS
  tested in CI, Windows untested").

## Verification you must actually run, locally, before reporting

1. `uv lock` produces `uv.lock`; `git status` shows it as a new tracked-to-be file
   and `.gitignore` no longer ignores it.
2. YAML parses: `uv run --with pyyaml --no-project python -c 'import yaml; yaml.safe_load(open(".github/workflows/ci.yml"))'`.
3. AC 5: export the tracked tree to a clean temp dir and run `uv sync --locked`
   there for both `--python 3.9` and `--python 3.14`; record the output.
4. AC 6: run the `package` job's steps locally — `uv build`, the content check,
   and the fresh-venv smoke test — and paste the real output. If an assertion
   fails, do **not** weaken it: report which assertion and why.
5. `wc -w README.md` before and after.
6. `grep -n 'uses:' .github/workflows/ci.yml` → two distinct SHAs, each with a
   `# vX.Y.Z` comment matching the brief.
7. Full suite once: `uv run pytest -q`.

## Report — `loop-notes/ci-and-badges/coder.md`

- Each acceptance criterion with the evidence (command → real output).
- The `package` step transcripts, verbatim.
- Anything in the brief that did not survive contact with reality, stated plainly.
- Confirmation that nothing outside the four files changed:
  `git status --porcelain` and `git diff --stat`.
