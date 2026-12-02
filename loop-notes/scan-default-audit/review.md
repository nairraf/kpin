# Cold Review: Bare `kpin scan` Default-Audit Fix

- **Branch / commits reviewed:** `scan-default-audit` (`d4ba8d5..9fd7361`)
- **Brief:** `loop-notes/architect.md`
- **Defect:** `~/ai/memory/projects/kpin/defects/scan-verb-crash.md`
- **Implementer report (`loop-notes/coder.md`):** not read (cold review)

## Findings

No findings (`0 HIGH`, `0 MEDIUM`, `0 LOW`).

The one-line fix at `kpin/cli.py:1627` (`p.set_defaults(silent=False, project=None, config=None)`) resolves the `AttributeError` at the parser contract without adding CLI flags, without masking usage errors, and without interfering with leaf parsers (`scan audit`, `scan history`).

### Verification of the 5 attack points

1. **User-visible defect fixed (`HOME=$(mktemp -d)` using `.venv/bin/kpin`):**
   - **No vault:** `kpin scan` and `kpin scan audit` both exited `1`, `stdout` empty, `stderr` byte-identical (`kpin: No vault configured. Run 'kpin init' in this directory or provide --project.`).
   - **Healthy vault:** `kpin scan` and `kpin scan audit` both exited `0`, `stderr` empty, `stdout` byte-identical (`OK: vault database present`, `OK: keyfile present`, `OK: keyfile perms 600 (600)`, `SKIP: not a git repo — skipping git checks`).
   - **FAIL vault (deleted `.kdbx`):** `kpin scan` and `kpin scan audit` both exited `1`, `stderr` empty, `stdout` byte-identical (`FAIL: vault database missing: ...`).
2. **Parent `set_defaults` vs. leaf parser precedence:**
   - Inspected Python 3.12 `argparse._SubParsersAction.__call__`: parent defaults populate `namespace` first; the selected leaf subparser parses remaining args into a fresh `subnamespace` (`parser.parse_known_args(arg_strings, None)`) and copies all keys onto `namespace` via `setattr(namespace, key, value)`. Neither `audit` nor `history` uses `default=argparse.SUPPRESS`, so leaf flags and leaf defaults always overwrite parent defaults.
   - Verified via `build_parser().parse_args(...)` and live CLI runs in `HOME=$(mktemp -d)`:
     - `scan audit --silent` -> `silent=True` (omits `SKIP`, `rc=0`)
     - `scan audit --project X` -> `project='X'` (resolves registry vault `X`, `rc=0`)
     - `scan audit --config $HOME/proj/.kpin --silent` -> `config=...`, `silent=True` (`rc=0`)
     - `scan history --shell zsh` -> `shell='zsh'` (`WARN .../.zsh_history: kpin add attribute MY_KEY ***`, `rc=1`)
   - Note: `args.silent=False` exists on `scan history`'s `Namespace`, which is harmless because `cmd_scan_history` (`kpin/cli.py:1058-1072`) only reads `args.shell` and `audit` still rejects `--shell` / `history` still rejects `--silent`. No parent default can shadow a leaf value anywhere.
3. **Usage errors not swallowed:**
   - All tested invalid invocations exited `2` in a throwaway home: `scan bogus`, `scan --silent`, `scan --project X`, `scan --config Y`, `scan history --silent`, `scan --silent history`, `scan audit --shell bash`, `scan --shell zsh history`.
4. **Tests are real (proved on a temporary copy with `kpin/cli.py` reverted to `d4ba8d5` and with 1-line source mutations):**
   - On the unfixed `d4ba8d5` copy, all 4 bare-`scan` TDD tests (`test_scan_bare_matches_audit_clean_vault`, `test_scan_bare_matches_audit_on_fail`, `test_scan_bare_matches_audit_git_fail`, `test_scan_bare_no_vault_matches_audit`) failed with `AttributeError: 'Namespace' object has no attribute 'project'`.
   - The 3 regression guards (`test_scan_audit_silent_still_hides_skip`, `test_scan_usage_errors_not_masked`, `test_scan_history_unaffected_by_scan_defaults`) passed on `d4ba8d5` by design (they guard invariant D2/D3/D5 behavior against a flawed fix) and each failed under a 1-line source mutation (see `## Tests that cannot fail`).
   - None of the 7 new tests assert only `rc`.
5. **Anything else that changed (`git diff --stat d4ba8d5..HEAD`):**
   - Code and tests: only `kpin/cli.py` (`+1` line at `:1627`) and `tests/test_scan.py` (`+105` lines at `:296-398`). Zero changes to `pyproject.toml`, `README.md`, `kpin/__init__.py`, or any other file in `kpin/` or `tests/`; no git tags at `HEAD`.
   - Non-code loop artifacts committed on `scan-default-audit`: `loop-notes/prompts/architect.md` (`06a99a0`), `loop-notes/architect.md` and `loop-notes/prompts/coder.md` (`7177101`), `loop-notes/coder.md` and `loop-notes/prompts/reviewer.md` (`9fd7361`). Drop or exclude `loop-notes/` when merging to `main` if `main` should carry only code and tests.

## Acceptance criteria

1. **D1 (Bare `kpin scan` runs the audit):** **PASS**
   - Deciding command output (`HOME=$(mktemp -d)`):
     ```text
     bare_rc=0 audit_rc=0
     OK: vault database present: /tmp/tmp.6RjDjkIijr/.kpin/demo.kdbx
     OK: keyfile present: /tmp/tmp.6RjDjkIijr/.keys/demo.key
     OK: keyfile perms 600 (600)
     SKIP: not a git repo — skipping git checks
     HEALTHY_STDOUT_MATCH
     HEALTHY_STDERR_MATCH
     bare_rc=1 audit_rc=1
     FAIL: vault database missing: /tmp/tmp.6RjDjkIijr/.kpin/demo.kdbx
     OK: keyfile present: /tmp/tmp.6RjDjkIijr/.keys/demo.key
     OK: keyfile perms 600 (600)
     SKIP: not a git repo — skipping git checks
     FAIL_STDOUT_MATCH
     FAIL_STDERR_MATCH
     ```
2. **D2 (Nothing else changes):** **PASS** (with note on `loop-notes/` branch artifacts)
   - `git diff d4ba8d5..HEAD -- kpin/ tests/ pyproject.toml README.md` modifies only `kpin/cli.py` (`+1` line) and `tests/test_scan.py` (`+105` lines); `loop-notes/` files were also added on the loop branch (`git diff --stat d4ba8d5..HEAD`).
   - `--help`, `scan --help`, `scan audit --help`, `scan history --help` are byte-for-byte identical to `d4ba8d5`:
     ```text
     HELP_IDENTICAL: --help
     HELP_IDENTICAL: scan --help
     HELP_IDENTICAL: scan audit --help
     HELP_IDENTICAL: scan history --help
     ```
   - `scan audit --silent`, `scan audit --project X`, `scan audit --config ... --silent`, and `scan history --shell zsh` all work as expected (`rc=0`, `rc=0`, `rc=0`, `rc=1` with redacted `***`), and bare invocations of `help`, `config`, `add`, `get`, `rm`, `mv`, `list`, `status`, `env`, `validate`, `run` match `d4ba8d5` exit codes (`0`, `0`, `2`, `2`, `2`, `2`, `1`, `1`, `1`, `1`, `1`).
3. **D3 (TDD):** **PASS**
   - Running the 7 new tests in a copy with `kpin/cli.py` checked out at `d4ba8d5` failed all 4 bare-`scan` tests on `AttributeError: 'Namespace' object has no attribute 'project'`:
     ```text
     FAILED ../../../../tmp/tmp.48yRXMWTvr/repo/tests/test_scan.py::test_scan_bare_matches_audit_clean_vault
     FAILED ../../../../tmp/tmp.48yRXMWTvr/repo/tests/test_scan.py::test_scan_bare_matches_audit_on_fail
     FAILED ../../../../tmp/tmp.48yRXMWTvr/repo/tests/test_scan.py::test_scan_bare_matches_audit_git_fail
     FAILED ../../../../tmp/tmp.48yRXMWTvr/repo/tests/test_scan.py::test_scan_bare_no_vault_matches_audit
     ================= 4 failed, 3 passed, 20 deselected in 17.87s ==================
     ```
   - `tests/test_scan.py` verifies `bare == audit` and `scan audit --silent` hiding `SKIP`.
4. **D4 (No version bump, no tag, no README edit):** **PASS**
   - Deciding command output:
     ```text
     git -C /home/tars/Projects/kpin-scan-fix diff --name-only d4ba8d5..HEAD -- kpin/ tests/ pyproject.toml README.md
     -> kpin/cli.py
     -> tests/test_scan.py
     git -C /home/tars/Projects/kpin-scan-fix tag -l --points-at HEAD
     -> (empty)
     ```
5. **D5 (Fix the cause, not the symptom):** **PASS**
   - `kpin/cli.py:872-934` (`cmd_scan`, `cmd_scan_audit`) is untouched; no `try/except AttributeError` or `getattr` workaround exists. Line `1627` is `p.set_defaults(silent=False, project=None, config=None)`.
   - Deciding command output for invalid invocations:
     ```text
     [scan bogus] rc=2 err_first_line=usage: kpin scan [-h] {audit,history} ...
     [scan --silent] rc=2 err_first_line=kpin: error: unrecognized arguments: --silent
     [scan --project X] rc=2 err_first_line=usage: kpin scan [-h] {audit,history} ...
     [scan --config Y] rc=2 err_first_line=usage: kpin scan [-h] {audit,history} ...
     [scan history --silent] rc=2 err_first_line=kpin: error: unrecognized arguments: --silent
     [scan --silent history] rc=2 err_first_line=kpin: error: unrecognized arguments: --silent
     ```
6. **Full suite passes:** **PASS**
   - Deciding command output (`cd /home/tars/Projects/kpin-scan-fix && uv run --no-sync pytest -q`):
     ```text
     Python 3.12.3
     ........................................................................ [ 46%]
     ........................................................................ [ 92%]
     ............                                                             [100%]
     156 passed in 332.75s (0:05:32)
     ```
   - `tests/test_scan.py` individually (`uv run --no-sync pytest tests/test_scan.py -v`): `27 passed in 70.59s`.

## Tests that cannot fail

None. Every new test in `tests/test_scan.py` asserts behavior beyond `rc` and fails under a one-line source mutation:

| Test (`tests/test_scan.py`) | Result on unfixed `d4ba8d5` copy | One-line source mutation that fails it |
| --- | --- | --- |
| `test_scan_bare_matches_audit_clean_vault` (`:310-322`) | **FAIL** (`AttributeError: ... 'project'`) | Remove `p.set_defaults(...)` at `kpin/cli.py:1627` (or set `silent=True` at `kpin/cli.py:1627` — verified in copy: fails `bare == audit` at `:318`). |
| `test_scan_bare_matches_audit_on_fail` (`:325-335`) | **FAIL** (`AttributeError: ... 'project'`) | Remove `p.set_defaults(...)` at `kpin/cli.py:1627` (or change `return fail` to `return 0` at `kpin/cli.py:934`). |
| `test_scan_bare_matches_audit_git_fail` (`:338-349`) | **FAIL** (`AttributeError: ... 'project'`) | Remove `p.set_defaults(...)` at `kpin/cli.py:1627` (or change `fail = 1` to `fail = 0` at `kpin/cli.py:910`). |
| `test_scan_bare_no_vault_matches_audit` (`:352-358`) | **FAIL** (`AttributeError: ... 'project'`) | Remove `p.set_defaults(...)` at `kpin/cli.py:1627` (or change `project=None` to `project="mock"` at `kpin/cli.py:1627`). |
| `test_scan_audit_silent_still_hides_skip` (`:361-371`) | PASS (regression guard for D2/D3) | Change `if not args.silent:` to `if True:` at `kpin/cli.py:904` — verified in copy: fails `assert 'SKIP' not in quiet['out']` at `:370`. |
| `test_scan_usage_errors_not_masked` (`:374-386`) | PASS (regression guard for D5) | Add `p.add_argument("--silent", action="store_true")` on `scan` at `kpin/cli.py:1627` — verified in copy: fails `assert r["rc"] == 2` on `["scan", "--silent"]` at `:378`. |
| `test_scan_history_unaffected_by_scan_defaults` (`:389-398`) | PASS (regression guard for D2 `history`) | Change `if args.scan_kind == "history":` to `if False:` at `kpin/cli.py:873` — verified in copy: fails `assert 'WARN' in r['out']` at `:396`. |

## Verdict

**APPROVE** — `0 HIGH`, `0 MEDIUM`, `0 LOW`.
