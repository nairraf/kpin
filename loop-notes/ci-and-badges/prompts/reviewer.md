RULES — apply to everything below, verbatim.

- Read-only context: `~/ai/memory/projects/kpin/` (`index.md`, `status.md`,
  `specs/release.md`, `specs/cli.md`, `constraints/platform.md`,
  `constraints/security.md`) and `~/ai/memory/global/workflow.md`.
- Write only `loop-notes/ci-and-badges/review.md` in `/home/tars/Projects/kpin-ci`.
  You are a reviewer: do not edit the workflow, README, lockfile or `.gitignore`.
- Do not start other agents. Do not push, tag or open a PR.

# ROLE: reviewer (cold, read-only)

You did not write this change and have not seen the implementer's report.
Change: `git -C /home/tars/Projects/kpin-ci diff f80a0dd..HEAD` plus untracked
files the implementer added (check `git status --porcelain`). Brief:
`loop-notes/ci-and-badges/architect.md`.

The repo had **no** `.github/` before this change. The change adds GitHub Actions
CI (three jobs), commits `uv.lock`, and puts two badges in the README.

## Attack list, in order of what costs most if wrong

1. **Would the workflow actually work on GitHub?** You cannot run Actions here,
   so replay each job's steps locally in a **copy** of the tree (`git archive
   HEAD | tar -x -C "$TMP"`, or `git worktree add` — never mutate the workspace)
   and report what breaks. For `package`, run every step verbatim, including the
   heredoc content checks and the fresh-venv smoke test.
2. **Supply chain.** Each `uses:` must be a 40-hex SHA plus a tag comment.
   Re-resolve both against `https://api.github.com/repos/<owner>/<repo>/git/ref/tags/<tag>`
   (deref annotated tags) and state whether the SHA in the file matches the tag
   it claims. Flag any unpinned `uses:`, any `docker://`, any `secrets`, any
   `pull_request_target`.
3. **Least privilege and blast radius.** `permissions`, `concurrency`, and a
   `timeout-minutes` on *every* job; `persist-credentials: false` on every
   checkout. Check the workflow cannot be triggered by an untrusted fork in a
   privileged context.
4. **Does it actually prove what it claims?** Would a genuinely broken wheel, a
   version mismatch between `pyproject.toml` and `kpin/__init__.py`, a missing
   `LICENSE`, or a leaked `.kdbx`/`.key` in the sdist make a job fail? Name the
   assertion that catches each — or report that nothing does. Try to defeat the
   content check with a thought experiment (e.g. what if `kpin/extra.py` were
   added? what if `tests/` were packaged?) and say whether the assertion holds.
5. **Honesty.** No Windows runner or Windows claim; no release/PyPI badge while
   there is no tag; badge alt text names the result; badge links land on proof,
   not the repo home; `README.md` ≤ 1,250 words with the Windows caveat intact.
6. **Scope.** Anything outside `.github/workflows/ci.yml`, `.gitignore`,
   `uv.lock`, `README.md` is a finding. So is any edit to `kpin/` or `tests/`.

## Report — `loop-notes/ci-and-badges/review.md`

Findings as `file:line — severity (HIGH/MEDIUM/LOW) — problem — required fix`,
then `## Acceptance criteria` (PASS/FAIL/UNTESTABLE per criterion, with the
command that decided it), then `## Tests that cannot fail` (which assertions a
broken artefact would still pass — including anything that can only be proven
after merge), then `## Verdict` (`APPROVE` or `CHANGES REQUIRED`, counts by
severity).

Be specific about what you could not verify here (anything that needs a real
Actions runner) — an honest UNTESTABLE beats a guessed PASS.
