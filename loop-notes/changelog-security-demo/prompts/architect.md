RULES — apply to everything below, verbatim.

- Read-only context: `~/ai/memory/projects/kpin/` (`index.md`, `status.md`,
  `specs/release.md`, `specs/cli.md`, `constraints/security.md`,
  `constraints/platform.md`) and `~/ai/memory/global/workflow.md`. Never write
  under `~/ai`, `~/.config/kpin`, `~/.kpin` or `~/.keys`.
- Write only inside `/home/tars/Projects/kpin-docs`.
- Tests: `cd /home/tars/Projects/kpin-docs && uv run pytest -q` — 156 tests,
  about 4 minutes. Run once at the end.
- Any kpin command needs a throwaway `HOME=$(mktemp -d)`.
- Do not start other agents. Do not push, tag or open a PR.

# ROLE: architect

Worktree: `kpin` at `cced977` (`origin/main`), branch `changelog-security-demo`.
The README already has CI and two badges. This change adds the three artefacts
that make the repo read as finished, plus the README hooks for them:

1. **`CHANGELOG.md`** — and it must be **regenerable**, because Ian wants it
   rebuilt at every milestone and official release, not hand-maintained.
2. **`SECURITY.md`** — a disclosure policy that is truthful about a project whose
   whole subject is secret material.
3. **A short terminal demo** — recorded, committed, and embedded in the README.

## Facts already verified (do not re-derive; check anything else yourself)

- Local tooling for the demo: `asciinema` 2.4.0 is installed at
  `~/.local/bin/asciinema` (via `uv tool install`); `agg` v1.9.0 is a single
  static binary downloadable from
  `https://github.com/asciinema/agg/releases/download/v1.9.0/agg-x86_64-unknown-linux-gnu`
  (record its sha256 when you fetch it — the requester will re-verify). `ffmpeg`
  is present. `vhs` is *not* installed and would need Chrome, so **vhs is out**.
- `git-cliff` is **not** available and is a Rust binary; `uvx` is not installed.
- Commit history is already conventional (`feat:`, `fix:`, `docs:`, `ci:`,
  `chore:`), and there are **no tags and no releases yet** — so the generated
  changelog has a single `Unreleased` section today and grows a released section
  the day a tag exists.
- `README.md` is 1,170 words against a hard ceiling of 1,250, and its install and
  platform sections are freshly reviewed. Do not rewrite them.
- The repo now has CI (`.github/workflows/ci.yml`): `test` on ubuntu 3.9/3.14,
  `test-macos` 3.14, and `package`, which builds the wheel and sdist and asserts
  their contents. Anything you add must not break the package job, and the
  sdist/wheel membership assertions may need extending — say precisely how.
- GitHub settings: the token available here **cannot** set repo topics or enable
  private vulnerability reporting (both 403 on fine-grained PAT). Those are Ian's
  to flip, so `SECURITY.md` must be written so it is correct the moment he does,
  and the brief must say exactly what he has to toggle and how the reviewer can
  confirm it.

## Frozen decisions — do not relitigate

- **D1. The changelog generator is ~120 lines of stdlib Python in
  `scripts/changelog.py`, with tests in `tests/test_changelog.py`.** No new
  runtime or dev dependency, no Rust binary, no `git-cliff` config that needs a
  wrapper anyway. It reads `git log`, groups conventional commits, and is
  idempotent: running it twice produces a byte-identical file.
- **D2. "Repeatable" means one command, from a clean checkout, producing the same
  file.** Specify the command, the mapping from commit types to Keep-a-Changelog
  sections, how breaking changes are marked (the `!` suffix *and* the
  `BREAKING CHANGE:` footer), how merge commits and non-conventional subjects are
  handled, and how tags delimit released sections once tags exist. Design the
  unreleased/released boundary now even though there are no tags — retrofitting
  it later is how changelogs rot.
- **D3. Do not add a CI job that fails when `CHANGELOG.md` is stale.** Between
  releases the file is *supposed* to lag the branch, and a check that regenerates
  on every push would also fight itself over the merge commit. If you want
  protection, it must be a `--check` mode the release step runs, and the brief
  must explain plainly why it is not in CI.
- **D4. `SECURITY.md` claims only what is true today.** Supported versions: the
  latest 0.x only, best-effort, single maintainer, no bounty. Reporting route:
  GitHub private vulnerability reporting on the repository (the brief names the
  exact toggle Ian must enable and the check that proves it). In scope: secrets
  reaching stdout/logs/agent context, keyfile and vault path handling, injection
  into the child environment, temp-file lifetime for attachments, unsafe
  defaults, and the audit's blind spots. Out of scope: an already-compromised
  machine, memory scraping, KDBX crypto itself (upstream pykeepass/KeePass), and
  physical access. Do not invent an email address.
- **D5. The demo is real and regenerable:** `demo/demo.sh` (the scripted session),
  `demo/demo.cast` (the recording) and `docs/demo.gif` (the render), with the
  exact commands to rebuild all three documented in `demo/README.md`. Values in
  the demo are obviously fake (`MOCK_*`), nothing real is typed, and the session
  must show the part that matters: a value going *into* a command and not onto
  the screen. Target 15–25 seconds and a GIF under 1.5 MB.
- **D6. README additions are minimal and inside budget:** the GIF right after the
  badges (or wherever it reads best — justify it), one line linking `CHANGELOG.md`
  and one linking `SECURITY.md`. Every link must resolve. Final `wc -w README.md`
  ≤ 1,250.
- **D7. Out of scope:** CONTRIBUTING, issue templates, release automation,
  PyPI/Trusted Publishing, version bumps, tagging, and any change to `kpin/` or
  the meaning of existing tests. The `package` job may gain assertions, never
  lose them.

## Deliverable: `loop-notes/changelog-security-demo/architect.md`

1. `## Context read` — note → constraint it imposed; skipped → why.
2. `## Changelog design` — file format skeleton, commit-type mapping table,
   breaking-change rules, merge/non-conventional handling, tag boundaries, the
   exact command, and a worked example of what today's history would generate.
3. `## Changelog tests` — each test name, the exact assertion, and the source
   mutation that would make it fail (TDD order: the failing test first).
4. `## SECURITY.md outline` — section by section, with the exact wording of the
   reporting route and the toggle Ian must enable.
5. `## Demo plan` — the scripted session line by line, what it proves, the
   recording and render commands with the pin and sha256 for `agg`, GIF budget,
   and how the README embeds it (alt text included).
6. `## README delta` and `## CI delta` — every changed line, word-count effect,
   and whether the package job's assertions need extending (exactly how).
7. `## Acceptance criteria` — numbered and testable, quoting D1-D7.
8. `## Non-goals` and `## Risks` — including what makes a generated changelog
   wrong in a way nobody notices (dropped commits, a merge that hides a `feat`,
   an idempotency bug that duplicates entries on the second run).

Do not write any file except `loop-notes/changelog-security-demo/architect.md`.
No code, no scripts, no SECURITY.md.
