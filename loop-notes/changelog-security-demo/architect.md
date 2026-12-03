# Architect Brief: Changelog Generator, Security Policy, and Terminal Demo

- **Worktree / branch:** `/home/tars/Projects/kpin-docs` on `changelog-security-demo` (base `cced977` on `origin/main`)
- **Target artefacts:**
  1. `scripts/changelog.py` + `tests/test_changelog.py` + generated `CHANGELOG.md`
  2. `SECURITY.md`
  3. `demo/demo.sh` + `demo/demo.cast` + `demo/README.md` + `docs/demo.gif`
  4. Minimal hooks in `README.md` and sdist assertions in `.github/workflows/ci.yml`
- **File scope for implementation:** `scripts/changelog.py` (new), `tests/test_changelog.py` (new), `CHANGELOG.md` (new, generated), `SECURITY.md` (new), `demo/demo.sh` (new), `demo/demo.cast` (new), `demo/README.md` (new), `docs/demo.gif` (new), `README.md` (3 minimal additions), `.github/workflows/ci.yml` (sdist assertions only). Zero changes to `kpin/`, existing `tests/test_*.py`, `pyproject.toml`, or `uv.lock`.

---

## Context read

### Read

- `~/ai/AGENTS.md` — Global memory system rules: never write under `~/ai`, use Conventional Commits, cold-context review gate applies to new scripts/parsers (`scripts/changelog.py`).
- `~/ai/memory/global/workflow.md` — Cross-model loop discipline (architect brief before implementation, explicit file scope, verbatim testable acceptance criteria), worktree rules, and PII rules (no OS usernames or `/home/<user>` paths in committed artefacts such as `demo/demo.cast` or `CHANGELOG.md`).
- `~/ai/memory/projects/kpin/index.md` — Project note map; confirmed active constraints (`platform`, `security`), active CLI contract (`specs/cli.md`), draft release spec (`specs/release.md`), and open Windows limitation.
- `~/ai/memory/projects/kpin/status.md` — Confirmed `v0.3.0` is current, CLI v9 verb-noun grammar (`add|get|list|rm|mv`) is shipped, PyPI publishing is on hold, and `kpin scan` (audit + history) is implemented.
- `~/ai/memory/projects/kpin/specs/release.md` — Confirmed no git tags or GitHub releases exist yet, `kpin` is not published to PyPI yet, and `pyproject.toml` + `kpin/__init__.py` both declare `0.3.0` (verified in CI `package` job; no version bump or tagging in this loop).
- `~/ai/memory/projects/kpin/specs/cli.md` — Authoritative CLI contract v9 (`init`, `add attribute KEY --stdin`, `list attributes`, `validate`, `run -- CMD`, `get`/`env` as human-only reveals, `scan`, exit codes `0`/`1`/`2`, attachment safe-basename validation, `--project` > `.kpin` precedence). Governed exact demo commands/outputs and `SECURITY.md` scope statements.
- `~/ai/memory/projects/kpin/constraints/security.md` — Threat model and non-negotiables: never print secrets on automated paths, `get`/`env` human-only, keyfiles are machine-local `0600` and never synced, mock-first testing (`MOCK_*` in temp `HOME`), CI least privilege (`permissions: contents: read`, pinned action SHAs), and `package` job as a security gate. Governed `SECURITY.md`, demo isolation, and CI sdist checks.
- `~/ai/memory/projects/kpin/constraints/platform.md` — Primary targets Linux and macOS, Windows unvalidated, `pykeepass` as sole runtime dependency (no new deps for changelog), portable `~` paths, `keepassxc-cli` not required.
- Repo files inspected: `README.md` (`1,170` words), `pyproject.toml` (`requires-python = ">=3.9"`, `packages = ["kpin"]`), `.github/workflows/ci.yml` (`test` 3.9/3.14, `test-macos` 3.14, `package`), `.gitignore`, `kpin/cli.py` (exact output strings for `init`/`add`/`list`/`validate`/`run` and exact audit/history/temp-file implementation for `SECURITY.md`), `tests/conftest.py`, `loop-notes/ci-and-badges/architect.md`, `loop-notes/ci-and-badges/coder.md` (verified setuptools default sdist contents), and full `git log` (42 commits on `cced977`, zero tags).

### Skipped

- `~/ai/memory/projects/kpin/journal.md` and `archives/` — Historical evidence only; lower authority than active specs/constraints per `workflow.md` and outside the read-only slice.
- `~/ai/memory/projects/kpin/decisions/*`, `specs/pykeepass.md`, `specs/run-attach.md`, `specs/run-clean-env.md`, `specs/scan.md`, `defects/*` — Outside the task's read-only slice; exact runtime behavior for `run`, `--clean-env`, `--attach`, and `scan` was verified directly against `kpin/cli.py` and `specs/cli.md`.

---

## Changelog design

### Core design (D1, D2, D3)

- **Location:** `scripts/changelog.py` (~120–150 lines, Python 3.9+ stdlib only: `argparse`, `dataclasses`, `pathlib`, `re`, `subprocess`, `sys`; `from __future__ import annotations`). No `tomllib` (3.11+ only), no `match`/`case` (3.10+ only), no third-party dependencies.
- **Exact command (D2):**
  ```bash
  python3 scripts/changelog.py
  ```
  (Equivalent via uv: `uv run python scripts/changelog.py` — identical output, zero external packages.)
- **CLI flags:**
  - `--repo PATH` — git repository root (default: `Path(__file__).resolve().parent.parent`).
  - `--output PATH` — output path (default: `<repo>/CHANGELOG.md`; `-` prints to stdout).
  - `--repo-url URL` — canonical HTTPS repository URL for Keep-a-Changelog compare/tag links (default: `https://github.com/nairraf/kpin`). Hardcoding the canonical URL from `pyproject.toml` avoids nondeterminism when clones use SSH aliases (`git@github-tars:...`), HTTPS remotes, or have no `origin` remote.
  - `--check` — regenerate in memory and compare bytes against `<output>`. Exit `0` if `<output>` exists and is byte-identical; exit `1` with `CHANGELOG.md is out of date. Run: python3 scripts/changelog.py` on stderr otherwise.
- **Why `--check` is NOT in CI (D3):**
  - Between releases, `CHANGELOG.md` is intentionally allowed to lag the working branch.
  - Putting `--check` in CI on every push/PR would fight itself: regenerating `CHANGELOG.md` requires a commit, and every `feat:`/`fix:` PR would either fail CI until it also regenerated `CHANGELOG.md` (creating guaranteed merge conflicts across parallel PRs) or break on merge commits changing `HEAD`.
  - `--check` is a **pre-release / milestone gate** run by the human or release checklist immediately before tagging, once the release commit is ready.
- **Idempotency by construction:** `scripts/changelog.py` **never** reads or patches an existing `CHANGELOG.md`. It always derives the entire file from `git log` and writes UTF-8 with `\n` line endings (`newline="\n"`) and a single trailing newline. Short hashes are always `full_hash[:7]` sliced in Python (never `%h`, which varies with user `core.abbrev`).

### File format skeleton (Keep a Changelog 1.1.0)

```markdown
# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

<!-- Generated by scripts/changelog.py — do not edit by hand. Regenerate with: python3 scripts/changelog.py -->

## [Unreleased]

### Breaking Changes

- <description> (`<sha7>`)
  - <single-line breaking note, only when a BREAKING CHANGE footer exists>

### Added

- <description> (`<sha7>`)
- **<scope>:** <description> (`<sha7>`)

### Changed

- ...

### Fixed

- ...

### Security

- ...

### Other

- <verbatim subject> (`<sha7>`)

## [0.3.0] - YYYY-MM-DD

### Added

- ...

[Unreleased]: https://github.com/nairraf/kpin/compare/v0.3.0...HEAD
[0.3.0]: https://github.com/nairraf/kpin/releases/tag/v0.3.0
```

- Empty subsections (`### ...`) are omitted.
- When `## [Unreleased]` has zero notable commits (e.g., `HEAD` is directly on the latest release tag), keep `## [Unreleased]` at the top with no subsections.
- When a tagged release has zero notable commits (e.g., a `chore:`/`docs:`-only tag), keep its `## [X.Y.Z] - YYYY-MM-DD` heading and emit `_No notable user-facing changes._` so the tag and its compare link never vanish.
- Section order within every release is fixed:
  1. `Breaking Changes`
  2. `Added`
  3. `Changed`
  4. `Fixed`
  5. `Security`
  6. `Other`
- Within each subsection, commits preserve `git log` reverse-chronological order (newest first).

### Commit-type mapping table

Header regex (Conventional Commits 1.0.0):

```python
HEADER_RE = re.compile(
    r"^(?P<type>[a-z][a-z0-9-]*)(?:\((?P<scope>[^()\r\n]+)\))?(?P<bang>!)?:\s+(?P<desc>.+)$"
)
```

Recognized conventional types are split into **mapped** and **explicitly omitted** sets:

| Commit header / condition | Keep-a-Changelog section | Notes |
| --- | --- | --- |
| Any commit with `!` before `:` **or** a `BREAKING CHANGE:` / `BREAKING-CHANGE:` footer | `Breaking Changes` | **Evaluated first.** Takes precedence over omitted types (`chore!:`, `docs!:`) so a breaking change is never silently dropped. |
| `feat` | `Added` | New user-facing capabilities. |
| `fix(security)` or `security` | `Security` | Security fixes and hardening. |
| `fix` (any other or no scope) | `Fixed` | Bug fixes. |
| `perf`, `refactor`, `revert` | `Changed` | Behavioral/structural changes and reverts. |
| `chore`, `docs`, `ci`, `test`, `style`, `build` | *Omitted* (unless breaking) | Internal maintenance, CI tweaks, loop-notes prompts/briefs/reviews (`chore: workspace prompt ...`, `docs: cold review ...`), and test plumbing. |
| Anything else (no match to `HEADER_RE`, or `<type>` not in mapped ∪ omitted) | `Other` | Non-conventional subjects (e.g. `v0.2.0: ...`, `kpin: ...`, `Add key_dir setting...`, `Revert "..."`, or typo'd types like `featt:`) are **preserved verbatim** under `Other` instead of silently dropped. |

### Breaking-change rules

1. **Detection:** A commit is breaking if **either** `HEADER_RE` matches with `bang == "!"` **or** the commit body contains a line starting with `BREAKING CHANGE:` or `BREAKING-CHANGE:` (per Conventional Commits 1.0.0 §13–14).
2. **Footer extraction (critical for real commit `55979a9`):** When a `BREAKING CHANGE:` or `BREAKING-CHANGE:` line appears in the commit body, collect text on that line plus any immediately following non-empty continuation lines, **stopping at the first blank line or next git trailer** (`^[A-Za-z0-9-]+(?:: | #)`). Collapse internal newlines/runs of whitespace to single spaces.
   - Example: in `55979a9`, the body ends with `BREAKING CHANGE: ...\n\n149 tests pass.` — stopping at the blank line extracts only the breaking-change statement and does **not** swallow `149 tests pass.`.
3. **No duplication:** A commit with *both* `!` and a `BREAKING CHANGE:` footer (like `55979a9`) produces **exactly one** bullet under `### Breaking Changes`:
   - Main bullet: `- <desc> (\`<sha7>\`)` (or `- **<scope>:** <desc> (\`<sha7>\`)` if scoped, or `- <subject> (\`<sha7>\`)` if non-conventional with a breaking footer).
   - Indented sub-bullet (only if a non-empty footer note was extracted and differs from `<desc>`): `  - <breaking_note>`.

### Merge commits and non-conventional subjects

- **Merge commits:** Query git with `git log --no-merges` (and **never** `--first-parent`).
  - `--no-merges` omits boilerplate 2+-parent merge commits (`Merge pull request #N ...`, `Merge branch '...'`) while traversing **all** parents of every merge commit, so every `feat:`, `fix:`, etc. from merged branches lands in the release where it was merged.
  - Squash merges have 1 parent and are therefore retained as normal commits.
  - Extracting commits uses unambiguous ASCII control delimiters: `--format=%x1e%H%x1f%s%x1f%b%x1f` (splitting on `\x1e` / `\x1f`, never on `---` or blank lines that can appear in commit bodies).
- **Non-conventional subjects:** Never silently dropped. Any non-merge commit whose subject does not match `HEADER_RE` with a recognized type lands in `### Other` with its full subject (trimmed, `\r\n` normalized to `\n`), or in `### Breaking Changes` if it carries a `BREAKING CHANGE:` / `BREAKING-CHANGE:` footer.

### Tag boundaries and semver ordering

1. **Discovery:** Query reachable tags on `HEAD`'s ancestry only:
   ```bash
   git for-each-ref --merged HEAD --format="%(refname:short)%09%(creatordate:short)" refs/tags
   ```
   - `--merged HEAD` excludes tags on unrelated/unmerged branches.
   - `%(creatordate:short)` uses the tagger date for annotated tags and committer date for lightweight tags, in the commit/tag's recorded timezone (machine-independent).
2. **Semver filtering & sorting:** Keep only tags matching:
   ```python
   TAG_RE = re.compile(
       r"^v?(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:-([0-9A-Za-z.-]+))?(?:\+[0-9A-Za-z.-]+)?$"
   )
   ```
   Non-semver tags (e.g., `wip`, `backup-2026`) are ignored. Sort tags in **ascending** semver order `T[0], T[1], ..., T[n-1]` by `(major, minor, patch, 1 if pre is None else 0, prerelease_tuple)` (numeric comparison on numeric prerelease identifiers, lexicographical on alphanumeric) so `v0.10.0 > v0.2.0 > v0.1.0` and `v1.0.0 > v1.0.0-rc.1`. Render sections in **descending** order (newest first).
3. **Exact commit range partitioning (no double-counting):**
   - When `n == 0` (no semver tags yet — **today's state**):
     - `Unreleased` = `git log --no-merges HEAD`
     - Link footer: `[Unreleased]: https://github.com/nairraf/kpin/commits/main`
   - When `n >= 1`:
     - `Unreleased` = `git log --no-merges HEAD --not T[0] ... T[n-1]`
     - Release `T[i]` (`i >= 1`) = `git log --no-merges T[i] --not T[0] ... T[i-1]`
     - Oldest release `T[0]` = `git log --no-merges T[0]`
     - Display label strips an optional leading `v` (`v0.3.0` → `## [0.3.0] - YYYY-MM-DD`), while link targets use the exact git tag name:
       - `[Unreleased]: <repo_url>/compare/<T[n-1]>...HEAD`
       - `[<ver_i>]: <repo_url>/compare/<T[i-1]>...<T[i]>` (for `i >= 1`)
       - `[<ver_0>]: <repo_url>/releases/tag/<T[0]>`

### Worked example: what today's history (`cced977`) generates

At `cced977` (42 commits on `origin/main`, 0 tags; the `84e2808` branch-prompt commit is `chore:` and omitted), `python3 scripts/changelog.py` produces:

```markdown
# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

<!-- Generated by scripts/changelog.py — do not edit by hand. Regenerate with: python3 scripts/changelog.py -->

## [Unreleased]

### Breaking Changes

- verb-noun CLI (add/get/list/rm/mv) with recycle-bin deletion (`55979a9`)
  - `kpin set ...` and `kpin entry add ...` are removed; selos and finance must move to `kpin add ...`.

### Added

- portable tilde paths and cross-platform resolution fallback (`cce7c11`)
- kpin scan — secret-sprawl audit + shell-history leak check (`4b3382f`)
- run --attach NAME:VAR for multiple attachments (`c4455ce`)
- run --clean-env with scoped allowlist extension (`a6769a7`)
- name new databases after the project (`2a319de`)
- run --password injects entry password as KPIN_PASSWORD (`f15cb25`)
- add kpin list entries|attributes|attachments (`6f7efe8`)

### Changed

- restore entry add subcommand (`8caac7e`)
- consolidate listing into kpin list (`ec37ad5`)

### Fixed

- bare `kpin scan` runs the audit instead of crashing (`da7dbe0`)
- never let Path.exists() raise on an unreadable parent (`d4ba8d5`)
- validate --entry, 0600 attachment outputs, TTY guard (`9e2d1a7`)

### Other

- v0.2.0: typed secret access, entry selection, run materialization (`8412a36`)
- Warn and confirm on kpin init when project name already registered (`c12112e`)
- Add key_dir setting; keep keyfiles separate from vaults (`bb7f03c`)
- Add kpin config command, XDG settings, pytest suite; rename pointer to .kpin (`5638606`)
- kpin: KeePassXC-backed secret injector for dev projects (`8cedd3c`)

[Unreleased]: https://github.com/nairraf/kpin/commits/main
```

*(When the implementation commit(s) for this branch land—e.g. `feat: add regenerable changelog generator`—regenerating `CHANGELOG.md` as the final step before commit will include that `feat:` entry cleanly under `### Added`, or if committed as `chore:`/`docs:` it will leave the list above exact.)*

---

## Changelog tests

All tests live in `tests/test_changelog.py` and run under `uv run pytest -q` (both Python 3.9 and 3.14, Linux and macOS).

**Hermeticity rule (critical for CI):** CI checks out with `fetch-depth: 1` and has no global git `user.name`/`user.email`, while developer laptops may have `commit.gpgsign=true`. Every git-backed test MUST create a synthetic repo under `tmp_path` with `GIT_CONFIG_NOSYSTEM=1`, `GIT_CONFIG_GLOBAL=/dev/null`, and `-c user.name=Test -c user.email=test@example.com -c commit.gpgsign=false -c tag.gpgsign=false`. Never read the real repo's `.git` in unit tests.

Implement strictly in TDD order (write each failing test before the corresponding production code in `scripts/changelog.py`):

| # | Test name | Exact assertion(s) | Source mutation that would make it fail |
| --- | --- | --- | --- |
| 1 | `test_parse_conventional_commit_types_and_scopes` | `feat: x` → `("Added", "x")`; `feat(cli): x` → `("Added", "**cli:** x")`; `fix: y` → `("Fixed", "y")`; `fix(security): z` and `security: w` → `("Security", ...)`; `perf:`/`refactor:`/`revert:` → `"Changed"`; `chore:`/`docs:`/`ci:`/`test:`/`style:`/`build:` → `None` (omitted). | Dropping `security` scope handling, omitting `refactor`, or failing to omit `chore`/`docs`/`ci`. |
| 2 | `test_parse_breaking_bang_and_footer_no_duplication` | (a) `feat!: drop old CLI` → `"Breaking Changes"`, no sub-bullet; (b) `fix: tightened perms` with `BREAKING CHANGE: rejects 0644` → `"Breaking Changes"` + sub-bullet; (c) `chore!: drop py38` (omitted type with `!`) → `"Breaking Changes"` (not omitted); (d) `fix: x` with `BREAKING-CHANGE: hyphen` → `"Breaking Changes"`; (e) `feat!: verb-noun` with `BREAKING CHANGE: old gone\n\n149 tests pass.` → **one** entry under `"Breaking Changes"`, sub-bullet equals `"old gone"`, `"149 tests pass."` is NOT present. | Checking omit-list before breaking flag, emitting two entries when both `!` and footer exist, ignoring `BREAKING-CHANGE:`, or reading footer past a blank line. |
| 3 | `test_parse_non_conventional_commits_preserved_in_other` | `"Add key_dir setting"`, `"v0.2.0: typed access"`, `"kpin: initial"`, `'Revert "feat: foo"'`, and `"featt: typo"` all classify to `"Other"` with their full subject preserved (never `None`). | Returning `None` on regex mismatch or treating any `^\w+:` prefix (`kpin:`) as an omitted type. |
| 4 | `test_render_unreleased_only_when_no_tags` | Synthetic repo with mixed commits and no tags renders a single `## [Unreleased]` heading, subsections strictly in canonical order (`Breaking Changes`, `Added`, `Changed`, `Fixed`, `Security`, `Other`), omitted types absent, and footer `[Unreleased]: https://github.com/nairraf/kpin/commits/main`. | Emitting empty `###` headings, wrong section order, or broken `[Unreleased]` link when 0 tags exist. |
| 5 | `test_render_tag_boundaries_and_semver_ordering` | Synthetic repo with lightweight `v0.1.0`, annotated `v0.2.0`, lightweight `v0.10.0`, non-semver tag `wip-note`, and 1 post-tag `feat:` commit renders headings in exact order `Unreleased`, `[0.10.0]`, `[0.2.0]`, `[0.1.0]`; `wip-note` is absent; every commit appears in exactly one release; compare links are `compare/v0.10.0...HEAD`, `compare/v0.2.0...v0.10.0`, `compare/v0.1.0...v0.2.0`, `releases/tag/v0.1.0`. | Sorting tags lexicographically (`0.2.0` before `0.10.0`), including non-semver tags, or using wrong `..` ranges that duplicate commits across tags. |
| 6 | `test_tag_on_unmerged_branch_ignored` | Synthetic repo with `v9.9.9` tagged on a side branch not merged into `HEAD` does not contain `9.9.9` or the side branch's commit in the rendered changelog. | Removing `--merged HEAD` from `git for-each-ref`. |
| 7 | `test_merge_commit_does_not_hide_branch_feats` | Synthetic repo with a `--no-ff` merge of a feature branch containing `feat: hidden feature` and `fix: hidden fix` renders both commits under `Added`/`Fixed` and does NOT render `Merge branch ...`. | Switching `git log --no-merges` to `--first-parent`, or omitting `--no-merges` so `Merge branch ...` leaks into `Other`. |
| 8 | `test_idempotent_two_runs_byte_identical` | Running `main(["--repo", str(repo)])` twice produces byte-identical `CHANGELOG.md` (`run1 == run2`) and every commit message appears with `.count(...) == 1`. | Reading/appending into existing `CHANGELOG.md` instead of regenerating from scratch. |
| 9 | `test_check_mode_fresh_stale_and_missing` | `--check` returns `1` with rebuild hint on stderr when `CHANGELOG.md` is missing; returns `0` immediately after generation; returns `1` after modifying `CHANGELOG.md` or adding a new `feat:` commit. | Always returning `0` in `--check` mode or ignoring missing output file. |
| 10 | `test_empty_unreleased_when_head_is_tagged` | Repo where `HEAD` is directly tagged `v0.3.0` keeps `## [Unreleased]` above `## [0.3.0] - ...` with no empty `###` subsections under `Unreleased`. | Dropping `## [Unreleased]` when empty or emitting blank `### Added` headings. |
| 11 | `test_empty_release_tag_with_only_omitted_commits` | Tag `v0.3.1` containing only a `chore:` commit still renders `## [0.3.1] - YYYY-MM-DD`, `_No notable user-facing changes._`, and its compare link. | Skipping tags with empty section dicts. |
| 12 | `test_short_hash_fixed_seven_chars_independent_of_core_abbrev` | Setting `git config core.abbrev 12` in the synthetic repo still yields 7-hex-char hashes (`re.fullmatch(r"[0-9a-f]{7}", sha)`). | Using git's `%h` instead of slicing `%H[:7]`. |
| 13 | `test_multiline_body_with_dashes_and_crlf_not_corrupted` | Commit body containing `---`, `===`, `\r\n`, and a body line `feat: fake injected` produces exactly 1 entry (the real subject) and no `\r` in output. | Splitting `git log` output on `---`/newlines instead of `\x1e`/`\x1f`, or omitting `\r\n` normalization. |

---

## SECURITY.md outline

`SECURITY.md` lives at the repo root and claims **only** what is true today (D4). **No email address is invented.**

### Section-by-section outline

1. **`# Security Policy`** — One-sentence framing: `kpin` handles secret material locally; this document states what is supported, how to report a vulnerability privately, and what is in and out of scope.
2. **`## Supported Versions`**
   - Compact table:
     | Version | Supported |
     | --- | --- |
     | Latest `0.x` (`main`) | Yes (best-effort) |
     | Older `0.x` | No |
   - Explicit statement: `kpin` is pre-1.0, maintained by a single maintainer on a best-effort basis, with no formal SLA and no bug bounty program.
3. **`## Reporting a Vulnerability`** — Exact reporting route wording:
   > Please report security vulnerabilities privately using **GitHub Private Vulnerability Reporting** on this repository:
   >
   > **https://github.com/nairraf/kpin/security/advisories/new**
   >
   > (Or open the repository's **Security** tab → **Advisories** → **Report a vulnerability**.)
   >
   > **Do not open a public GitHub issue** for a security vulnerability.
   - What to include:
     - `kpin --version`, Python version, and operating system
     - Minimal reproduction steps using **mock/dummy data only** — never send real secrets, `.kdbx` vaults, or `.key` files
     - Observed vs. expected security impact, and any suggested fix
   - Expectation: Single maintainer, best-effort triage and remediation; coordinated disclosure once a fix is available. No bug bounty.
4. **`## Scope`**
   - **`### In Scope`**
     - **Secrets reaching stdout, stderr, logs, or agent context** from non-reveal commands (`run`, `add`, `rm`, `mv`, `list`, `validate`, `status`, `init`, `config`, `scan`), error/usage messages, or redacted outputs.
     - **Keyfile and vault path handling:** keyfile permissions (must be created `0600` on POSIX), attachment filename traversal / `--output` directory escapes, symlink or config-resolution bugs (`--config`, `$KPIN_CONFIG`, `--project`, `.kpin` walk-up, portable path fallback).
     - **Injection into the child environment:** unintended exposure of the entry password without `--password`, `--clean-env` allowlist bypasses leaking parent environment variables, or `--attach NAME:VAR` env-var validation/overwrite bugs.
     - **Temp-file lifetime and permissions for attachments:** materialized attachments (`run --name`, `run --attach`) written with loose permissions, predictable paths, or left on disk after exit (when `--keep` is not set).
     - **Unsafe defaults:** destructive commands targeting the wrong vault, silent vault/entry overwrites, flag-abbreviation ambiguity, or fabricated default secrets.
     - **Audit and history-scanner blind spots (`kpin scan`):** `kpin scan audit` missing tracked vault/keyfile/`.env` leaks or bad keyfile permissions, or `kpin scan history` emitting unredacted values or missing `kpin add|set` inline secret leaks.
   - **`### Out of Scope`**
     - **An already-compromised machine or user account:** `kpin` runs as the local user with access to local vault and keyfile files; defending against malware or an attacker already executing as the user is outside `kpin`'s threat model.
     - **Memory scraping and process inspection:** reading secrets from process memory, `/proc/<pid>/environ`, `ps e`, or swap/core dumps by a privileged or same-UID process.
     - **KDBX cryptography and file format itself:** KDBX 4 encryption, Argon2 KDF, and container parsing are provided by upstream `pykeepass` and the KeePass specification (report KDBX crypto/parser issues upstream).
     - **Physical access** to an unlocked device or backup media containing both `.kdbx` and `.key`.
     - **Intentional reveal commands and CLI flags:** `kpin get` and `kpin env` exist to print values for a human operator; passing secrets via `--value` exposes them in process arguments and shell history by design (use `--stdin` or interactive prompting instead).
     - **Keyfile loss or user-initiated syncing:** vaults are keyfile-only; syncing `~/.keys/*.key` to cloud storage or git is a deployment error, not a vulnerability in `kpin`.
5. **`## Security Model Summary`** — Three short factual bullets reinforcing the trust boundary (one `.kdbx` + machine-local `0600` `.key` per project; no network calls or telemetry; secrets injected into one child process only).

### Exact GitHub toggle Ian must enable (and how to confirm it)

Because the fine-grained PAT here returns `403` on repository security settings (and topics), Ian must flip this once on GitHub:

1. **Toggle to enable:**
   - Open `https://github.com/nairraf/kpin/settings/security_analysis` (**Settings → Code security** / **Security & analysis**).
   - Enable **Private vulnerability reporting**.
   - *(Optional, separate from `SECURITY.md`: under the repo's main page **About** gear icon, add topics such as `keepass`, `kdbx`, `secrets`, `cli`, `python`, `security`.)*
2. **How Ian or a reviewer confirms it is enabled:**
   - **Admin API check (definitive):**
     ```bash
     gh api repos/nairraf/kpin/private-vulnerability-reporting
     ```
     Must return HTTP 200 with `{"enabled": true}`.
   - **Signed-in browser check (reviewer without admin):** Visit `https://github.com/nairraf/kpin/security/advisories` while logged into GitHub; the **"Report a vulnerability"** button is visible and opens `https://github.com/nairraf/kpin/security/advisories/new` (not a 404).
   - *(Verified 2026-12-03: logged-out `curl` cannot prove this toggle because GitHub redirects unauthenticated `/security/advisories/new` to `/login` (`302`) and omits the button for signed-out visitors regardless of toggle state.)*

---

## Demo plan

### Artefacts (D5)

- `demo/demo.sh` — Executable bash script driving a real `kpin` session in a throwaway `HOME=$(mktemp -d)` directory (`XDG_CONFIG_HOME="$HOME/.config"`, `unset KPIN_CONFIG`, `trap 'rm -rf "$DEMO_ROOT"' EXIT`). Resolves `kpin` on `PATH` *before* overriding `HOME` so it never touches real `~/.kpin`, `~/.keys`, `~/.config/kpin`, or the repo working tree. Uses a clean `$ ` prompt (no username/hostname PII) and obviously-fake `MOCK_*` values.
- `demo/demo.cast` — Asciicast v2 recording produced by `asciinema` 2.4.0 (`~/.local/bin/asciinema`).
- `docs/demo.gif` — Animated GIF rendered from `demo/demo.cast` by `agg` v1.9.0.
- `demo/README.md` — Exact prerequisites, pinned `agg` download + SHA-256 verification, recording command, render command, and hygiene/size checks to regenerate all artefacts.

### Scripted session — line by line

Terminal geometry: **`86` columns × `24` rows** (every line fits without wrapping; all output stays visible on the final frame without scrolling). Typing speed: ~30–35 ms/char with ~0.8–1.2 s pause between steps and a ~2.5 s hold on the final frame (target total duration: **18–22 seconds**, strictly within the **15–25 second** budget).

| Step | Visible command / comment | Exact `kpin` / shell output | What it proves |
| --- | --- | --- | --- |
| 1 | `# 1. Create a per-project vault + 0600 keyfile`<br>`kpin init --project demo-app` | `Created /tmp/tmp.XXXXXX/demo-app/.kpin`<br>`Created vault: /tmp/tmp.XXXXXX/home/.kpin/demo-app.kdbx`<br>`Keyfile: /tmp/tmp.XXXXXX/home/.keys/demo-app.key (keep secret, never sync)`<br>`Entry: 'default'` | One command provisions an isolated KDBX vault, a `0600` keyfile, and a local `.kpin` pointer. |
| 2 | `# 2. Store a secret (value never echoed back)`<br>`printf %s 'MOCK_API_KEY_9f8e7d' \| kpin add attribute MOCK_API_KEY --stdin` | `Added MOCK_API_KEY on 'default'` | Value is obviously fake (`MOCK_*`), written via `--stdin`, and `kpin add` prints only status + key name, never the value. |
| 3 | `# 3. Agent-safe inspection: names and presence only`<br>`kpin list attributes`<br>`kpin validate MOCK_API_KEY` | `MOCK_API_KEY`<br>`MOCK_API_KEY: present` | Safe for agents and scripts: names and presence without revealing values. |
| 4 | `# 4. Inject into one child process — shell stays clean`<br>`echo "shell: ${MOCK_API_KEY:-<unset>}"`<br>`kpin run -- sh -c 'echo "child: got ${#MOCK_API_KEY}-char secret"'` | `shell: <unset>`<br>`child: got 19-char secret` | The core point: `MOCK_API_KEY` is absent in the shell, arrives inside the child process (`19-char secret`), and **never prints to stdout**. |

### Tool pins, SHA-256, and exact rebuild commands

- **`asciinema`:** `2.4.0` (already installed at `~/.local/bin/asciinema`).
- **`agg`:** pinned to **`v1.9.0`** (published `2026-05-29T18:13:31Z`; **never committed to the repo**).
  - Linux `x86_64` binary (`agg-x86_64-unknown-linux-gnu`, `15,904,064` bytes):
    - URL: `https://github.com/asciinema/agg/releases/download/v1.9.0/agg-x86_64-unknown-linux-gnu`
    - SHA-256 (verified 2026-12-03 by both `curl | sha256sum` and GitHub Releases API `digest`):
      `f111e315cd71056b116302342553dd765b7297579ed511f111d0cedb442aeda6`
  - macOS `arm64` binary (`agg-aarch64-apple-darwin`, `13,754,592` bytes, documented in `demo/README.md` for Apple Silicon rebuilds):
    - URL: `https://github.com/asciinema/agg/releases/download/v1.9.0/agg-aarch64-apple-darwin`
    - SHA-256 (from GitHub Releases API `digest`, 2026-12-03):
      `742b2b6230529b72f310acb835e9479496000f2eabc97b0993cabe1d7fe70171`

1. **Fetch & verify `agg` v1.9.0 (Linux x86_64, outside the repo):**
   ```bash
   AGG_BIN="${TMPDIR:-/tmp}/agg-v1.9.0"
   curl -fsSL -o "$AGG_BIN" \
     https://github.com/asciinema/agg/releases/download/v1.9.0/agg-x86_64-unknown-linux-gnu
   echo "f111e315cd71056b116302342553dd765b7297579ed511f111d0cedb442aeda6  $AGG_BIN" | sha256sum -c -
   chmod +x "$AGG_BIN"
   ```
2. **Record `demo/demo.cast`:**
   ```bash
   asciinema rec \
     --overwrite \
     --cols 86 \
     --rows 24 \
     --env TERM \
     --idle-time-limit 2.5 \
     --title "kpin — inject KeePass secrets without printing them" \
     --command "bash demo/demo.sh" \
     demo/demo.cast
   ```
   *(Passing `--env TERM` prevents `asciinema` from recording host `$SHELL` or other env metadata into the cast header.)*
3. **Render `docs/demo.gif`:**
   ```bash
   "$AGG_BIN" \
     --theme monokai \
     --font-size 16 \
     --fps-cap 15 \
     --speed 1 \
     demo/demo.cast docs/demo.gif
   ```
4. **Post-render checks (mandatory before committing):**
   - Duration of `demo/demo.cast` (last event timestamp) is strictly within **`15.0`–`25.0` seconds** (tune `TYPE_DELAY` / `STEP_PAUSE` in `demo/demo.sh` if CPU speed pushes it outside range).
   - Size of `docs/demo.gif` is strictly **`< 1.5 MB` (`< 1,572,864` bytes)** (if ever over budget, reduce `--fps-cap` to `10` or `--font-size` to `14` and update `demo/README.md`).
   - `demo/demo.cast` contains **zero** `/home/` or `/Users/` paths and zero real secrets; only `/tmp/...` and `MOCK_*`.

### README embed and placement justification (D5, D6)

- **Placement:** Immediately after the 3-bullet summary (after `README.md:12`) and right before `## Install`.
  - *Justification:* Placing the GIF *above* the tagline pushes the 1-sentence pitch and 3 value bullets below the fold before the reader knows what `kpin` is. Placing it directly after the 3 bullets lets a visitor read what `kpin` does in 5 seconds, watch the 20-second proof, and land straight on `## Install`.
- **Exact Markdown line (with descriptive alt text):**
  ```markdown
  ![kpin terminal demo: init vault, add secret via stdin, inject into a child command without printing it](docs/demo.gif)
  ```

---

## README delta

Baseline `wc -w README.md`: **`1,170` words** (ceiling: `1,250`, remaining budget: `80` words).
**Untouched:** `## Install` (lines 14–36), platform wording (line 25), all existing quick-start/command/security sections.

| Location in `README.md` | Exact added line(s) | Word delta (`wc -w`) |
| --- | --- | --- |
| After line 12 (end of intro bullets, before `## Install`) | `![kpin terminal demo: init vault, add secret via stdin, inject into a child command without printing it](docs/demo.gif)` | `+17` |
| After line 156 (end of `## Vault layout, config & security`, before `## Development & license`) | `To report a security vulnerability, see [SECURITY.md](SECURITY.md).` | `+7` |
| After line 167 (end of `## Development & license`) | `Release history lives in [CHANGELOG.md](CHANGELOG.md).` | `+5` |
| **Total** | **3 lines added (plus separating blank lines)** | **`+29` → `1,199` words (51 under 1,250 ceiling)** |

All three relative links (`docs/demo.gif`, `SECURITY.md`, `CHANGELOG.md`) resolve to committed repo files.

---

## CI delta

File: `.github/workflows/ci.yml`.

1. **No changelog freshness job added (D3).**
2. **`test` (Linux 3.9, 3.14) and `test-macos` (macOS 3.14):** No YAML edits needed. `uv run --no-sync pytest -q` automatically runs `tests/test_changelog.py` alongside the existing 156 tests.
3. **`package` job — wheel assertions:** Already require every member to be `kpin/*.py` or `kpin-<version>.dist-info/*`, so `scripts/`, `demo/`, `docs/`, `CHANGELOG.md`, and `SECURITY.md` are already guaranteed excluded from the wheel. Zero existing assertions removed or weakened (D7).
4. **`package` job — sdist assertion extensions (lines 146–155):**
   - Today's setuptools default sdist (`packages = ["kpin"]`, no `MANIFEST.in`) includes `LICENSE`, `README.md`, `pyproject.toml`, `kpin/*.py`, `kpin.egg-info/*`, and `tests/test_*.py` — it does not include `demo/`, `docs/`, or `scripts/`.
   - Extend the sdist assertions so a future `MANIFEST.in` or packaging tweak can never ship the ~1 MB GIF, cast recording, or repo-only scripts inside a PyPI sdist:

   ```python
   forbidden_parts = {
       ".agents",
       "AGENTS.md",
       ".kpin",
       "loop-notes",
       ".git",
       ".venv",
       "demo",
       "docs",
       "scripts",
   }
   forbidden_suffixes = (".kdbx", ".key", ".keyx")
   forbidden_asset_suffixes = (".gif", ".cast")
   with tarfile.open(sdist, "r:gz") as tf:
       for member in tf.getnames():
           parts = pathlib.PurePosixPath(member).parts
           base = parts[-1] if parts else ""
           assert not (forbidden_parts & set(parts)), f"Forbidden path in sdist: {member}"
           assert not base.lower().endswith(forbidden_suffixes), f"Forbidden secret file in sdist: {member}"
           assert not base.lower().endswith(forbidden_asset_suffixes), f"Forbidden demo/media asset in sdist: {member}"
           assert base != ".env" and not base.startswith(".env."), f"Forbidden .env in sdist: {member}"
   ```

   - `CHANGELOG.md` and `SECURITY.md` are intentionally **not** forbidden in sdist (standard root docs if ever included later) and remain excluded from the wheel.
   - Least-privilege settings (`permissions: contents: read`, `persist-credentials: false`, pinned action SHAs, no `secrets`) remain untouched.

---

## Acceptance criteria

1. **D1 — Stdlib changelog generator & tests:**
   > "The changelog generator is ~120 lines of stdlib Python in `scripts/changelog.py`, with tests in `tests/test_changelog.py`. No new runtime or dev dependency, no Rust binary, no `git-cliff` config that needs a wrapper anyway. It reads `git log`, groups conventional commits, and is idempotent: running it twice produces a byte-identical file."
   - **Test:** `scripts/changelog.py` exists (~120–160 lines), imports stdlib only, passes syntax/runtime on both Python 3.9 and 3.14; `tests/test_changelog.py` implements all 13 tests above; `git diff pyproject.toml uv.lock` is empty; `cd /home/tars/Projects/kpin-docs && uv run pytest -q` passes all 156 existing tests + all new changelog tests (`169 passed`, 0 failed, 0 skipped).
2. **D2 — Repeatable single-command generation with full commit/tag semantics:**
   > "'Repeatable' means one command, from a clean checkout, producing the same file."
   - **Test:** Running `python3 scripts/changelog.py` twice in a row produces byte-identical `CHANGELOG.md` (`sha256sum` identical before/after second run); running `python3 scripts/changelog.py --repo <clean-clone> --output -` matches committed `CHANGELOG.md` byte-for-byte; `CHANGELOG.md` contains `## [Unreleased]`, surfaces `55979a9` once under `### Breaking Changes` (without duplicating `!` and `BREAKING CHANGE:` and without swallowing `149 tests pass.`), preserves the 5 early non-conventional commits under `### Other`, omits `chore:`/`docs:`/`ci:`/`test:` noise, and all tag-boundary, numeric-semver, and `--no-merges` tests pass.
3. **D3 — `--check` mode exists, NOT in CI:**
   > "Do not add a CI job that fails when `CHANGELOG.md` is stale... If you want protection, it must be a `--check` mode the release step runs, and the brief must explain plainly why it is not in CI."
   - **Test:** `python3 scripts/changelog.py --check` exits `0` on the committed `CHANGELOG.md`, exits `1` when `CHANGELOG.md` is modified or absent; `grep -i 'changelog' .github/workflows/ci.yml` returns 0 matches.
4. **D4 — Truthful `SECURITY.md` + handoff toggle:**
   > "`SECURITY.md` claims only what is true today. Supported versions: the latest 0.x only, best-effort, single maintainer, no bounty. Reporting route: GitHub private vulnerability reporting on the repository... Do not invent an email address."
   - **Test:** `SECURITY.md` exists at repo root; contains `https://github.com/nairraf/kpin/security/advisories/new`; contains zero email addresses (`grep -E '[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}' SECURITY.md` returns 0 matches); states latest `0.x` only, single maintainer, best-effort, no bounty; covers every in-scope and out-of-scope item listed in D4. Coder/reviewer handoff repeats the exact toggle (`Settings → Code security / Security & analysis → Private vulnerability reporting`) and `gh api repos/nairraf/kpin/private-vulnerability-reporting` verification check for Ian.
5. **D5 — Real, regenerable, clean demo under budget:**
   > "The demo is real and regenerable: `demo/demo.sh` (the scripted session), `demo/demo.cast` (the recording) and `docs/demo.gif` (the render), with the exact commands to rebuild all three documented in `demo/README.md`. Values in the demo are obviously fake (`MOCK_*`), nothing real is typed, and the session must show the part that matters: a value going *into* a command and not onto the screen. Target 15–25 seconds and a GIF under 1.5 MB."
   - **Test:** `demo/demo.sh`, `demo/demo.cast`, `demo/README.md`, and `docs/demo.gif` exist; `demo/demo.sh` creates a throwaway `HOME=$(mktemp -d)` and cleans it up on `EXIT`; `demo/demo.cast` is valid asciicast v2 with final timestamp between `15.0` and `25.0` seconds, contains `MOCK_API_KEY` and `child: got 19-char secret`, and matches zero `/home/` or `/Users/` paths; `file docs/demo.gif` reports GIF image data and `stat -c%s docs/demo.gif` is `< 1572864`; `demo/README.md` documents the exact commands and `agg` v1.9.0 SHA-256 `f111e315cd71056b116302342553dd765b7297579ed511f111d0cedb442aeda6`; no `agg` binary is committed in the repo.
6. **D6 — Minimal README hooks inside word budget:**
   > "README additions are minimal and inside budget: the GIF right after the badges (or wherever it reads best — justify it), one line linking `CHANGELOG.md` and one linking `SECURITY.md`. Every link must resolve. Final `wc -w README.md` ≤ 1,250."
   - **Test:** `wc -w README.md` ≤ `1,250` (expected `1,199`); `git diff cced977 -- README.md` touches zero lines in `## Install` or platform wording; `README.md` embeds `docs/demo.gif` with non-empty alt text and links `CHANGELOG.md` and `SECURITY.md`; every relative link target in `README.md` exists in the repo.
7. **D7 — Strict scope and intact/strengthened `package` job:**
   > "Out of scope: CONTRIBUTING, issue templates, release automation, PyPI/Trusted Publishing, version bumps, tagging, and any change to `kpin/` or the meaning of existing tests. The `package` job may gain assertions, never lose them."
   - **Test:** `git diff cced977 -- kpin/ pyproject.toml uv.lock tests/test_commands.py tests/test_config.py tests/test_crud.py tests/test_init.py tests/test_resolve.py tests/test_run.py tests/test_scan.py tests/conftest.py tests/helpers.py` is empty; none of `CONTRIBUTING.md`, `.github/ISSUE_TEMPLATE`, release workflows, or git tags exist; running the `.github/workflows/ci.yml` `package` job's `uv build` + verification script locally from a clean `git archive HEAD` export passes with exit `0` and enforces the new `demo`/`docs`/`scripts`/`.gif`/`.cast` sdist guards without dropping any prior assertion.

---

## Non-goals

- `CONTRIBUTING.md`, `.github/ISSUE_TEMPLATE/`, PR templates, `CODEOWNERS`.
- Release automation workflows, version bumps, git tagging, GitHub Releases.
- PyPI / Trusted Publishing setup or edits to `pyproject.toml` / `uv.lock`.
- Any edit to `kpin/` source code or existing test semantics.
- A CI job checking `CHANGELOG.md` freshness (explicitly excluded by D3).
- Flipping GitHub repo settings (`private_vulnerability_reporting`, repo topics) — cannot be done with current token; handed off to Ian.
- Using `vhs`, `git-cliff`, or committing the `agg` binary into the repository.

---

## Risks

1. **Silently dropped commits in generated changelog:** A regex that discards non-conventional subjects would silently erase `kpin`'s 5 early commits (`8cedd3c`–`8412a36`) and any future typo'd prefix; evaluating the omit-list before breaking-change detection would drop a `chore!:` breaking change. *Mitigation:* breaking check runs first; non-conventional subjects land in `### Other`; covered by tests #2 and #3.
2. **Merge commit hiding a `feat` or `fix`:** Running `git log --first-parent` hides every commit on merged feature branches; omitting `--no-merges` leaks boilerplate `Merge pull request #N` lines into `### Other`. *Mitigation:* always run `git log --no-merges` (never `--first-parent`); covered by test #7.
3. **Idempotency bug duplicating entries on second run:** Editing/prepending an existing `CHANGELOG.md` duplicates entries whenever the generator is re-run. *Mitigation:* regenerate the entire file from scratch from `git log` without reading the existing file; covered by test #8.
4. **Double-counted breaking commits or swallowed trailer noise (real commit `55979a9`):** `55979a9` has both `feat!:` and a `BREAKING CHANGE:` footer followed by a blank line and `149 tests pass.`. Naive parsers either emit two bullets or swallow `149 tests pass.` into the breaking note. *Mitigation:* single boolean breaking flag + stop footer parsing at blank line or next trailer; covered by test #2.
5. **Cross-machine nondeterminism:** Using `%h` (varies with `core.abbrev`), host local timezone, or parsing `git remote get-url origin` (breaks on SSH alias `github-tars` or remote-less clones) breaks D2 byte-identical repeatability. *Mitigation:* slice `%H[:7]` in Python, use `%(creatordate:short)`, canonical HTTPS default URL, explicit UTF-8 `\n` output; covered by test #12.
6. **CI shallow checkout & missing git config failing `test_changelog.py`:** `actions/checkout` defaults to `fetch-depth: 1` and runners have no global git identity; developer machines may enable `commit.gpgsign`. *Mitigation:* every git test uses an isolated `tmp_path` repo with `GIT_CONFIG_NOSYSTEM=1`, `GIT_CONFIG_GLOBAL=/dev/null`, and explicit `-c` flags.
7. **Python 3.9 compatibility drift:** Host Python is 3.12 while CI runs 3.9 and 3.14. Using `tomllib`, `match`, or unguarded PEP 604 union syntax breaks the 3.9 leg. *Mitigation:* `from __future__ import annotations` and Python 3.9 stdlib only; verified under `uv run --python 3.9 pytest tests/test_changelog.py`.
8. **Demo leaking host paths/secrets or missing size/duration budget:** Forgetting `HOME=$(mktemp -d)` / `unset KPIN_CONFIG` could hit real vaults; omitting `--env TERM` records host `$SHELL`; slow Argon2 KDF could push duration past 25 s or high FPS past 1.5 MB. *Mitigation:* strict temp-`HOME` isolation + `EXIT` trap, `MOCK_*` values only, `--env TERM --idle-time-limit 2.5`, post-render assertions on duration (`15–25s`), size (`< 1.5 MB`), and grep for `/home/` or `/Users/`.
9. **`SECURITY.md` advisory link inactive until Ian flips the GitHub toggle:** `https://github.com/nairraf/kpin/security/advisories/new` returns 404 to signed-in users until Private Vulnerability Reporting is enabled in repo settings. *Mitigation:* explicit handoff instructions and `gh api` verification command included in this brief and in the final merge handoff.
10. **Demo media or `scripts/` leaking into a future PyPI sdist:** Safe under current setuptools defaults, but a later `MANIFEST.in` could pull in the ~1 MB GIF. *Mitigation:* extend `.github/workflows/ci.yml` `package` job sdist assertions to explicitly forbid `demo`, `docs`, `scripts`, `.gif`, and `.cast`.
