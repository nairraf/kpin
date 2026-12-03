# Cold Review: Changelog Generator, Security Policy, and Terminal Demo

- **Reviewed range:** `git -C /home/tars/Projects/kpin-docs diff cced977..HEAD` (commits `84e2808`..`444fd6f`, clean working tree)
- **Brief:** `loop-notes/changelog-security-demo/architect.md`
- **Test environment:** Linux `x86_64`, Python `3.12.3` (system), `3.9.25`, `3.14.9` (`uv`); all tests, clones, mutations, and package builds ran in `/tmp` exports without mutating the workspace.

## Findings

No findings (`0 HIGH, 0 MEDIUM, 0 LOW`).

### Attack-list verification notes

1. **Completeness & no duplication:** On a clean clone of `HEAD`, `git log --no-merges --format=%H` listed `48` commits: `18` appear in `CHANGELOG.md` (18 unique 7-char hashes, zero duplicates) and `30` belong to omitted conventional types (`chore`, `docs`, `ci`, `test`, `style`, `build`) without `!`. Under `### Breaking Changes`, `55979a9` appears exactly once with sub-bullet `` `kpin set ...` and `kpin entry add ...` are removed; selos and finance must move to `kpin add ...`. `` and without swallowing `149 tests pass.`.
2. **Idempotency & environment independence:** Two consecutive runs of `python3 scripts/changelog.py` on a clean clone at a separate `/tmp` path with `git config core.abbrev 12` and remote `git@github-tars:fakeowner/fakerepo.git` produced identical `sha256sum` (`20aea36e782a2f8d27462b9db75a9e63710323aeebf6e00cdaabe8e95238c44a`), byte-identical to committed `CHANGELOG.md`, with `\n`-only line endings and one trailing newline.
3. **Tag boundaries:** Tested against a throwaway repo with `v0.1.0` (lightweight), `v0.2.0` (annotated), `v0.10.0` (lightweight), and `not-semver`. Output rendered `Unreleased`, `[0.10.0]`, `[0.2.0]`, `[0.1.0]` in numeric semver descending order, omitted `not-semver`, placed each commit in exactly one section, and emitted compare/tag links `compare/v0.10.0...HEAD`, `compare/v0.2.0...v0.10.0`, `compare/v0.1.0...v0.2.0`, and `releases/tag/v0.1.0`.
4. **Test quality & mutation proof:** All 13 tests in `tests/test_changelog.py` pass on Python `3.9.25` and `3.14.9` (full suite: `169 passed` on clean export). Four subtle behaviours were mutated in `/tmp` copies and confirmed to fail with `AssertionError` (see `## Tests that cannot fail`).
5. **Demo safety & honesty:** `demo/demo.sh` (`100755`) sets `set -euo pipefail`, resolves `KPIN_BIN="$(command -v kpin)"` before setting `HOME="$DEMO_HOME"` and `XDG_CONFIG_HOME="$DEMO_HOME/.config"`, unsets `KPIN_CONFIG`, and registers `trap cleanup EXIT` immediately after `mktemp -d`. Only `MOCK_API_KEY_9f8e7d` is used, and it appears once in `demo/demo.cast` (in the typed `printf` command); `kpin add` prints `Added MOCK_API_KEY on 'default'`, `echo "shell: ${MOCK_API_KEY:-<unset>}"` prints `shell: <unset>`, and `kpin run` prints `child: got 19-char secret`. `demo/demo.cast` has zero `/home/` or `/Users/` paths and final timestamp `19.439363` s (budget `15.0`–`25.0` s). `docs/demo.gif` is valid GIF89a (`848 x 560`), `165,610` bytes (`< 1,572,864` bytes), and regenerates byte-for-byte with `/home/tars/.local/bin/agg` (`1.9.0`, SHA-256 `f111e315cd71056b116302342553dd765b7297579ed511f111d0cedb442aeda6`).
6. **`SECURITY.md` accuracy:** Every technical claim matches `kpin/cli.py` and `pyproject.toml`: `0.3.0` single-maintainer best-effort status with no SLA or bounty; `0600` keyfile (`kpin/cli.py:432-433`); non-reveal vs `get`/`env` split (`kpin/cli.py:1406-1419`); `_safe_attachment_name`, `resolve_config`, `_resolve_portable_path`, `--password`, `_clean_env`, `_parse_attach`, `NamedTemporaryFile` `0600` + `finally` `os.unlink`, `cmd_scan_audit`, and `_redact_kpin_history`; zero matches for `urllib|socket|requests|http` in `kpin/`; zero email addresses in `SECURITY.md`.
7. **CI guards:** Replaying `uv build` and the `.github/workflows/ci.yml` `package` verification script on a clean `git archive HEAD` export passed (`9` files in wheel, clean sdist). Adding `docs/x.gif`, `demo/x.cast`, and a `MANIFEST.in` including them to a `/tmp` copy fired both `forbidden_parts` (`demo`, `docs`) and `forbidden_asset_suffixes` (`.cast`, `.gif`) assertions. Diff inspection confirms zero existing assertions in `.github/workflows/ci.yml` were removed or weakened and no other jobs/steps changed.
8. **Scope & links:** `git diff --name-only cced977..HEAD` touches only the brief's target files plus `loop-notes/changelog-security-demo/*`; `kpin/`, `pyproject.toml`, `uv.lock`, and existing `tests/test_*.py` diffs are empty, and `git tag -l` is empty. `wc -w README.md` is `1199` (`<= 1,250`); all relative links (`LICENSE`, `docs/demo.gif`, `SECURITY.md`, `CHANGELOG.md`) resolve to existing files.

## Acceptance criteria

- **D1 — Stdlib changelog generator & tests:** **PASS** *(Note: `scripts/changelog.py` is `241` lines vs the brief's `~120–160` estimate; stdlib-only and Python 3.9+ clean.)*
  - `wc -l /home/tars/Projects/kpin-docs/scripts/changelog.py` → `241`
  - `uv run --project /home/tars/Projects/kpin-docs pytest -q "$TMP/export/tests"` → `169 passed in 273.09s`
  - `uv run --python 3.9 --no-project --with pytest --with pykeepass pytest -q "$TMP/work/tests/test_changelog.py"` → `13 passed in 0.78s`
  - `uv run --python 3.14 --no-project --with pytest --with pykeepass pytest -q "$TMP/work/tests/test_changelog.py"` → `13 passed in 0.43s`
  - **UNTESTABLE (host OS):** CI `test-macos` (`macos-latest`, Python 3.14) could not run on this Linux host; requires running GitHub Actions `test-macos` or `pytest` on macOS.
- **D2 — Repeatable single-command generation with full commit/tag semantics:** **PASS**
  - `python3 "$TMP/other-path-repo/scripts/changelog.py" --repo "$TMP/other-path-repo"` (twice, with `core.abbrev 12` and fake SSH remote) → both runs `sha256sum` `20aea36e782a2f8d27462b9db75a9e63710323aeebf6e00cdaabe8e95238c44a`, matching `CHANGELOG.md`; `\r` absent, single trailing `\n`.
  - Independent commit-count check on `$TMP/clone1` → `18 included + 30 omitted = 48 total`; `55979a9` once under `Breaking Changes` without `149 tests pass.`.
  - Throwaway tagged repo check → `Unreleased`, `0.10.0`, `0.2.0`, `0.1.0`; `not-semver` excluded; compare/tag links exact.
- **D3 — `--check` mode exists, NOT in CI:** **PASS**
  - `python3 /home/tars/Projects/kpin-docs/scripts/changelog.py --repo /home/tars/Projects/kpin-docs --check` → exit `0`.
  - On `$TMP/other-path-repo`, stale `CHANGELOG.md` and missing `CHANGELOG.md` both exited `1` with `CHANGELOG.md is out of date. Run: python3 scripts/changelog.py`.
  - `grep -i 'changelog' /home/tars/Projects/kpin-docs/.github/workflows/ci.yml` → 0 matches.
- **D4 — Truthful `SECURITY.md` + handoff toggle:** **PASS** (content & claims) / **UNTESTABLE** (live GitHub toggle)
  - `grep -E '[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}' /home/tars/Projects/kpin-docs/SECURITY.md` → 0 matches; contains `https://github.com/nairraf/kpin/security/advisories/new`, `Latest 0.x (main)`, single maintainer, best-effort, no SLA, no bug bounty.
  - `grep -rnE 'urllib|socket|requests|http' /home/tars/Projects/kpin-docs/kpin/` → 0 matches.
  - **UNTESTABLE (GitHub setting):** Whether Private Vulnerability Reporting is enabled on `github.com/nairraf/kpin` cannot be verified without repository admin credentials or a signed-in browser check. Ian must verify via `gh api repos/nairraf/kpin/private-vulnerability-reporting` returning `{"enabled": true}` or opening `https://github.com/nairraf/kpin/security/advisories` while signed in.
- **D5 — Real, regenerable, clean demo under budget:** **PASS** (Linux artefacts & regeneration) / **UNTESTABLE** (macOS `agg` binary hash)
  - Cast check on `demo/demo.cast` → `version: 2`, `86x24`, last event timestamp `19.439363` s, `MOCK_API_KEY_9f8e7d` appears `1` time (typed `printf`), `Added MOCK_API_KEY on 'default'`, `shell: <unset>`, `child: got 19-char secret` present, zero `/home/` or `/Users/` matches.
  - `bash /home/tars/Projects/kpin-docs/demo/demo.sh` → exit `0`, runs cleanly in temp `HOME`.
  - `file /home/tars/Projects/kpin-docs/docs/demo.gif` → `GIF image data, version 89a, 848 x 560`; `wc -c` → `165610` bytes (`< 1572864`); regenerated GIF matches `sha256sum` `3941980b205161cca4c5262460b53c3d5b8eed72ea791486bd0f6337662ae1ba`.
  - `sha256sum /home/tars/.local/bin/agg` → `f111e315cd71056b116302342553dd765b7297579ed511f111d0cedb442aeda6` (matches `demo/README.md`).
  - `git -C /home/tars/Projects/kpin-docs ls-files | grep -E '(^|/)agg($|-)'` → 0 matches.
  - **UNTESTABLE (host OS):** `demo/README.md:34` macOS `agg-aarch64-apple-darwin` SHA-256 (`742b2b6230529b72f310acb835e9479496000f2eabc97b0993cabe1d7fe70171`) and macOS `agg` rendering could not be verified on this Linux `x86_64` host; requires verification on Apple Silicon macOS.
- **D6 — Minimal README hooks inside word budget:** **PASS**
  - `wc -w /home/tars/Projects/kpin-docs/README.md` → `1199`.
  - `git -C /home/tars/Projects/kpin-docs diff cced977..HEAD -- README.md` → only 3 non-blank lines added (`docs/demo.gif`, `SECURITY.md`, `CHANGELOG.md`); `## Install` and platform wording untouched.
  - All 4 relative targets (`LICENSE`, `docs/demo.gif`, `SECURITY.md`, `CHANGELOG.md`) resolve to existing files.
- **D7 — Strict scope and intact/strengthened `package` job:** **PASS**
  - `git -C /home/tars/Projects/kpin-docs diff --stat cced977..HEAD -- kpin/ pyproject.toml uv.lock tests/test_commands.py tests/test_config.py tests/test_crud.py tests/test_init.py tests/test_resolve.py tests/test_run.py tests/test_scan.py tests/conftest.py tests/helpers.py` → empty; `git tag -l` → empty.
  - Replay of `uv build` + CI `package` verification script on clean export → `Verified wheel (9 files) and sdist cleanly for kpin 0.3.0`; adding `docs/x.gif`, `demo/x.cast`, and `MANIFEST.in` in `/tmp/pkg_bite` triggered both `Forbidden path in sdist` and `Forbidden demo/media asset in sdist` assertions.

## Tests that cannot fail

None. All 13 tests in `tests/test_changelog.py` make substantive assertions that fail on single-line source regressions in `scripts/changelog.py`:

1. `test_parse_conventional_commit_types_and_scopes` — remove `"refactor"` from `CHANGED` (`scripts/changelog.py:23`).
2. `test_parse_breaking_bang_and_footer_no_duplication` *(proven in `/tmp`)* — drop `not follow.strip() or` in `_breaking()` (`scripts/changelog.py:46`); failed with `AssertionError: assert 'old gone 149 tests pass.' == 'old gone'`.
3. `test_parse_non_conventional_commits_preserved_in_other` — return `None, subject` instead of `"Other", subject` in `classify()` (`scripts/changelog.py:70`).
4. `test_render_unreleased_only_when_no_tags` — swap `"Fixed"` and `"Security"` in `SECTIONS` (`scripts/changelog.py:21`).
5. `test_render_tag_boundaries_and_semver_ordering` *(proven in `/tmp`)* — sort tags with `key=lambda item: item[0]` instead of `_semver_key(item[0])` (`scripts/changelog.py:138`); failed with `AssertionError: assert ['Unreleased', '0.2.0', '0.10.0', '0.1.0'] == ['Unreleased', '0.10.0', '0.2.0', '0.1.0']`.
6. `test_tag_on_unmerged_branch_ignored` — remove `"--merged", "HEAD",` from `_tags()` (`scripts/changelog.py:128-129`).
7. `test_merge_commit_does_not_hide_branch_feats` *(proven in `/tmp`)* — replace `"--no-merges"` with `"--first-parent"` in `_commits()` (`scripts/changelog.py:97`); failed with `AssertionError: assert 'hidden feature' in ...`.
8. `test_idempotent_two_runs_byte_identical` — open `output` with mode `"a"` instead of `"w"` in `main()` (`scripts/changelog.py:235`).
9. `test_check_mode_fresh_stale_and_missing` — replace `return 1` with `return 0` in `--check` mismatch branch (`scripts/changelog.py:233`).
10. `test_empty_unreleased_when_head_is_tagged` — pass `"_No notable user-facing changes._"` as `empty_text` for `## [Unreleased]` in `build_changelog()` (`scripts/changelog.py:194`).
11. `test_empty_release_tag_with_only_omitted_commits` — pass `None` instead of `"_No notable user-facing changes._"` in `build_changelog()` (`scripts/changelog.py:202`).
12. `test_short_hash_fixed_seven_chars_independent_of_core_abbrev` *(proven in `/tmp`)* — use `%h` and `fields[0].strip()` instead of `%H` and `fields[0].strip()[:7]` (`scripts/changelog.py:101,107`); failed with `AssertionError: assert ['f7d1b81d1c7d'] == ['f7d1b81']`.
13. `test_multiline_body_with_dashes_and_crlf_not_corrupted` — split `git log` output on `"\n---\n"` instead of `"\x1e"` (`scripts/changelog.py:103`).

## Verdict

**APPROVE** — `0 HIGH, 0 MEDIUM, 0 LOW`.

Remaining out-of-band checks before/after merge: Ian confirms GitHub Private Vulnerability Reporting is enabled (`gh api repos/nairraf/kpin/private-vulnerability-reporting`), and CI validates `test-macos` on `macos-latest` (macOS `agg` SHA-256 in `demo/README.md` remains unverified from Linux).
