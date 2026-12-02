# Architect Brief: Bare `kpin scan` Default-Audit Fix

- **Worktree / branch:** `/home/tars/Projects/kpin-scan-fix` on `scan-default-audit` (base `d4ba8d5`)
- **Defect:** `~/ai/memory/projects/kpin/defects/scan-verb-crash.md`
- **Scope:** 1-line parser fix in `kpin/cli.py` + regression tests in `tests/test_scan.py`

---

## Context read

### Read

- `~/ai/AGENTS.md` — Global memory system rules (read-only bootstrap; no writes under `~/ai`, review-gate expectations).
- `~/ai/memory/global/workflow.md` — Cross-model loop structure (architect brief before implementation, exact file scope, verbatim acceptance criteria, no self-reported verification) and worktree boundaries.
- `~/ai/memory/projects/kpin/index.md` — Project note map; confirmed `scan-verb-crash` is the active defect and `specs/cli.md` / `specs/scan.md` are the active contracts.
- `~/ai/memory/projects/kpin/status.md` — Current release phase (`v0.3.0`, 149 tests, `isolated_env` hermeticity via `chdir` to mock home).
- `~/ai/memory/projects/kpin/specs/cli.md` — CLI contract v9: exit codes (`0` success, `1` error/`KpinError`, `2` usage error), "flags follow the arguments" (no global flag before verb/noun), `scan` unchanged from v8, no secret values on stdout.
- `~/ai/memory/projects/kpin/specs/scan.md` — `kpin scan` audit checks, `OK`/`WARN`/`FAIL`/`SKIP` output format, exit codes (`0` on OK/WARN, `1` on any FAIL), `--silent` hiding `SKIP`, and `kpin scan history [--shell bash|zsh|fish]` redaction rules. Also flagged a spec-vs-code note: `specs/scan.md:35` shows `kpin scan [--silent] [--project NAME] [--config PATH]` while the shipped CLI since `4b3382f` only accepts those flags on `kpin scan audit` (see `## Fix` and `## Risks`).
- `~/ai/memory/projects/kpin/defects/scan-verb-crash.md` — Root cause description (`args.project`/`args.config` only defined on leaf parsers), plus the two separate cosmetic loose ends (`SETTING_KEYS` duplicate `clean_env_extra`, `rm password` hint) explicitly excluded from this fix.
- `~/ai/memory/projects/kpin/decisions/cli-grammar.md` — Rationale for strict verb–noun grammar, no positional values, and why flags follow positionals (cross-Python argparse consistency across 3.9–3.14).
- `~/ai/memory/projects/kpin/constraints/security.md` — Never print secret values on automated/scan paths; test in isolated temp homes with mock vaults only; never touch `~/.config/kpin`, `~/.kpin`, or `~/.keys`.
- `~/ai/memory/projects/kpin/constraints/platform.md` — Python 3.9+ stdlib-only (`pykeepass` only runtime dep), cross-platform Linux/macOS/Windows behavior (including `os.name != "nt"` perm check in `cmd_scan_audit`).
- `kpin/cli.py`, `tests/test_scan.py`, `tests/conftest.py`, `tests/helpers.py`, `pyproject.toml`, `README.md` — Verified current parser structure, `cmd_scan` / `cmd_scan_audit` / `cmd_scan_history`, `run_cli` helper (catches `SystemExit` and `KpinError`, propagates `AttributeError`), `requires-python = ">=3.9"`, and existing `README.md` wording.

### Skipped

- `~/ai/memory/projects/kpin/journal.md` and `archives/` — Historical log only; authority hierarchy places active specs/defects/decisions above journals, and git history (`git log -p -L 1624,1640:kpin/cli.py`) already gave exact provenance (`4b3382f` through `55979a9`).
- `~/ai/memory/projects/kpin/specs/pykeepass.md`, `specs/release.md`, `specs/run-attach.md`, `specs/run-clean-env.md`, `decisions/architecture.md`, `decisions/naming.md`, `decisions/password-injection-optin.md`, `defects/windows-unvalidated.md` — Unrelated to `scan` argument parsing and dispatch.

---

## Reproduction

### Bare `kpin scan` crash on an initialized vault (throwaway home)

Command run:

```bash
HOME=$(mktemp -d) bash -c '
  mkdir -p "$HOME/proj" && cd "$HOME/proj"
  /home/tars/Projects/kpin-scan-fix/.venv/bin/kpin init --project demo
  echo "--- bare kpin scan ---"
  /home/tars/Projects/kpin-scan-fix/.venv/bin/kpin scan; echo "EXIT=$?"
  echo "--- kpin scan audit ---"
  /home/tars/Projects/kpin-scan-fix/.venv/bin/kpin scan audit; echo "EXIT=$?"
'
```

Actual output:

```text
Created /tmp/tmp.aWriXN07C0/proj/.kpin
Created vault: /tmp/tmp.aWriXN07C0/.kpin/demo.kdbx
Keyfile: /tmp/tmp.aWriXN07C0/.keys/demo.key (keep secret, never sync)
Entry: 'default'
--- bare kpin scan ---
Traceback (most recent call last):
  File "/home/tars/Projects/kpin-scan-fix/.venv/bin/kpin", line 10, in <module>
    sys.exit(main())
             ^^^^^^
  File "/home/tars/Projects/kpin-scan-fix/kpin/cli.py", line 1663, in main
    rc = dispatch(args)
         ^^^^^^^^^^^^^^
  File "/home/tars/Projects/kpin-scan-fix/kpin/cli.py", line 1657, in dispatch
    return handler(args)
           ^^^^^^^^^^^^^
  File "/home/tars/Projects/kpin-scan-fix/kpin/cli.py", line 875, in cmd_scan
    return cmd_scan_audit(args)
           ^^^^^^^^^^^^^^^^^^^^
  File "/home/tars/Projects/kpin-scan-fix/kpin/cli.py", line 879, in cmd_scan_audit
    config = resolve_config(args.project, args.config)
                            ^^^^^^^^^^^^
AttributeError: 'Namespace' object has no attribute 'project'
EXIT=1
--- kpin scan audit ---
OK: vault database present: /tmp/tmp.aWriXN07C0/.kpin/demo.kdbx
OK: keyfile present: /tmp/tmp.aWriXN07C0/.keys/demo.key
OK: keyfile perms 600 (600)
SKIP: not a git repo — skipping git checks
EXIT=0
```

Running bare `kpin scan` with no vault configured produces the exact same `AttributeError` traceback instead of `kpin: No vault configured...`.

### Finding on other bare verbs (D2 audit)

Tested every other verb with no noun/args in a throwaway home (`HOME=$(mktemp -d)`) and verified against `build_parser()` (`kpin/cli.py:1421-1643`):

| Command | Exit | Actual behaviour today | Parser reason |
| --- | --- | --- | --- |
| `kpin add` | `2` | `kpin add: error: the following arguments are required: <noun>` | `add_subparsers(dest="kind", required=True)` (`cli.py:1438`) |
| `kpin get` | `2` | `kpin get: error: the following arguments are required: <noun>` | `add_subparsers(dest="kind", required=True)` (`cli.py:1473`) |
| `kpin rm` | `2` | `kpin rm: error: the following arguments are required: <noun>` | `add_subparsers(dest="kind", required=True)` (`cli.py:1515`) |
| `kpin mv` | `2` | `kpin mv: error: the following arguments are required: <noun>` | `add_subparsers(dest="kind", required=True)` (`cli.py:1541`) |
| `kpin list` | `1` (or `0`) | Runs `cmd_list` with default `kind="entries"` (`No vault configured` when empty; lists entries when configured) | `common(p)` on `list` + optional positional `kind` (`nargs="?"`, `cli.py:1497-1512`) |
| `kpin status` / `env` / `validate` / `run` | `1` | `kpin: No vault configured...` | Leaf parsers with `common(p)` directly |
| `kpin config` | `0` | Delegates to `show` | Leaf parser |
| `kpin help` | `0` | Prints `_TASKS` | Leaf parser |

**Separate finding:** None of the other verbs crash on a bare invocation. `scan` is the **only** command in `build_parser()` with a non-required `add_subparsers(...)` (`kpin/cli.py:1627`), so this defect is unique to `scan` and only `scan` is modified.

### Current behaviour of flags on bare `kpin scan`

Tested in a throwaway home on `d4ba8d5`:

- `kpin scan --silent` → exit `2`: `kpin: error: unrecognized arguments: --silent` (+ positional/value hint)
- `kpin scan --project demo` → exit `2`: `kpin scan: error: argument scan_kind: invalid choice: 'demo' (choose from 'audit', 'history')`
- `kpin scan --config foo.json` → exit `2`: `kpin scan: error: argument scan_kind: invalid choice: 'foo.json' (choose from 'audit', 'history')`
- `kpin scan bogus` → exit `2`: `kpin scan: error: argument scan_kind: invalid choice: 'bogus' (choose from 'audit', 'history')`

---

## Fix

### Root cause

In `kpin/cli.py:1624-1640`, `p = sub.add_parser("scan", ...)` intentionally omits `required=True` on `scan_sub = p.add_subparsers(dest="scan_kind")` so bare `kpin scan` parses `scan_kind=None` and falls through in `cmd_scan()` (`kpin/cli.py:872-875`) to `cmd_scan_audit(args)`.

However, `cmd_scan_audit(args)` reads three attributes:
1. `args.project` (`kpin/cli.py:879`)
2. `args.config` (`kpin/cli.py:879`)
3. `args.silent` (`kpin/cli.py:904`, reached whenever CWD is not a git repo)

Those three attributes are only registered on the `audit` leaf subparser (`kpin/cli.py:1631-1633`), so when no leaf subparser runs, `args` is `Namespace(command='scan', scan_kind=None)` and none of the three exist.

### Chosen mechanism

Set the default audit-namespace attributes directly on the `scan` subparser via `p.set_defaults(...)`.

### Exact code shape (`kpin/cli.py:1624-1640`)

```python
    p = sub.add_parser(
        "scan", help="audit the vault setup and shell history for secret sprawl"
    )
    p.set_defaults(silent=False, project=None, config=None)
    scan_sub = p.add_subparsers(dest="scan_kind")
    audit = scan_sub.add_parser(
        "audit", help="check vault/keyfile/.kpin/git hygiene (default)"
    )
    audit.add_argument("--silent", action="store_true", help="suppress SKIP lines")
    audit.add_argument("--project", help="project name (registry lookup)")
    audit.add_argument("--config", help="path to a .kpin config file")
    hist = scan_sub.add_parser("history", help="check shell history for leaked values")
    hist.add_argument(
        "--shell", choices=["bash", "zsh", "fish"], help="restrict to one shell"
    )
    hist.add_argument("--project", help="project name (registry lookup)")
    hist.add_argument("--config", help="path to a .kpin config file")
```

Only line 1627 (`p.set_defaults(silent=False, project=None, config=None)`) is added. `cmd_scan`, `cmd_scan_audit`, `cmd_scan_history`, and all other parsers remain untouched.

### Why this is minimal and fixes the cause (not the symptom)

1. **Single-line contract fix at the source:** `scan` is the parser that permits `scan_kind=None` to mean `audit`, so `scan` owns supplying the default `Namespace` fields (`silent=False, project=None, config=None`) that `cmd_scan_audit` requires. No `try/except AttributeError`, no `getattr` band-aids in `cmd_scan_audit`.
2. **Exact precedence with leaf subparsers (Python 3.9–3.13):** In `argparse.ArgumentParser.parse_known_args`, `self._defaults` populates missing attributes on `namespace` before the subparser runs, and any flags passed to `audit` (`--silent`, `--project`, `--config`) or `history` (`--shell`, `--project`, `--config`) overwrite those attributes on the same `namespace`. When omitted on `audit`, `audit`'s own defaults (`False`, `None`, `None`) are identical.
3. **Cannot mask a genuine usage error:** `set_defaults` registers **zero** CLI flags or positionals on `p`. Every unrecognized flag (`--bogus`, `--silent`, `--shell`), unrecognized noun (`bogus`), or misplaced flag (`scan --silent history`, `scan history --silent`, `scan audit --shell bash`) is still rejected by `_StrictParser` / `scan_sub` with exit code `2`.
4. **No change to `--help` output or other verbs:** `kpin scan --help`, `kpin scan audit --help`, and `kpin scan history --help` are byte-for-byte identical.

### Behaviour of `--silent`, `--project`, `--config` on bare `kpin scan`

**Unchanged — all three remain exit-2 usage errors on bare `kpin scan`:**

- `kpin scan --silent` → exit `2` (`unrecognized arguments: --silent`)
- `kpin scan --project NAME` → exit `2` (`invalid choice: 'NAME' (choose from 'audit', 'history')`)
- `kpin scan --config PATH` → exit `2` (`invalid choice: 'PATH' (choose from 'audit', 'history')`)

To pass audit flags, users continue to use `kpin scan audit [--silent] [--project NAME] [--config PATH]` (matching `README.md` and `specs/cli.md`'s "flags follow the arguments" rule). Bare `kpin scan` resolves the vault via `$KPIN_CONFIG` or the walked-up `.kpin` file, identically to bare `kpin scan audit`.

### Rejected alternatives

- **Adding `--silent`, `--project`, `--config` to `p` (with `default=argparse.SUPPRESS` on `audit`/`hist`):** Would allow `kpin scan --silent history` to parse with `silent=True` and **silently swallow a real usage error**, would allow flags before the noun (`kpin scan --silent audit`, violating `specs/cli.md:45`), would alter `kpin scan --help` to advertise `--silent` ahead of `{audit,history}`, and would require duplicating 5 argument definitions with fragile `SUPPRESS` overrides.
- **Flattening `scan` to an optional positional (`nargs="?"`, like `list`):** Would break `kpin scan audit --help` and `kpin scan history --help` (violating D2) and would accept invalid cross-noun combinations (`kpin scan audit --shell bash`, `kpin scan history --silent`) unless reimplemented manually.
- **Rewriting `sys.argv` in `main()` to insert `"audit"`:** Bypassed by `tests/helpers.py:25` (`build_parser().parse_args(args)`) and risks hijacking `kpin scan --help`.
- **`try/except AttributeError` or `getattr(args, ..., None)` in `cmd_scan_audit`:** Explicitly forbidden by D5; hides parser bugs instead of fixing the parser contract.

---

## Test plan

All new tests go in **`tests/test_scan.py`** (run while iterating with `uv run pytest tests/test_scan.py -q`, then full suite `uv run pytest -q` once at the end).

Tests are listed in **TDD order**: tests 1–4 **must fail on `d4ba8d5`** with `AttributeError: 'Namespace' object has no attribute 'project'` (note: `tests/helpers.py:run_cli` catches only `SystemExit` and `KpinError`, so `AttributeError` fails the test immediately with the real traceback).

1. **`test_scan_bare_matches_audit_clean_vault`** *(TDD — fails on `d4ba8d5`)*
   - **Setup:** Non-git temp dir `project = mock_vault["home"] / "proj"` containing `.kpin` pointing to `mock_vault`; `monkeypatch.chdir(project)`.
   - **Run:** `bare = run_cli(["scan"])` and `audit = run_cli(["scan", "audit"])`.
   - **Exact assertions:**
     - `assert bare["rc"] == 0`
     - `assert bare["err"] == ""`
     - `assert bare == audit` (exact equality on `rc`, `out`, `err`)
     - `assert "OK: vault database present" in bare["out"]`
     - `assert "OK: keyfile present" in bare["out"]`
     - `assert "SKIP: not a git repo" in bare["out"]` (proves `silent=False`, not `True`)
     - `assert "FAIL" not in bare["out"]`
   - **One-line mutation that fails it:** Remove `p.set_defaults(silent=False, project=None, config=None)` at `kpin/cli.py:1627` (raises `AttributeError: ... 'project'`); or omit `silent=False` from `set_defaults` (raises `AttributeError: ... 'silent'` at `kpin/cli.py:904`); or set `silent=True` (fails `bare == audit` and `"SKIP: not a git repo" in bare["out"]`).

2. **`test_scan_bare_matches_audit_on_fail`** *(TDD — fails on `d4ba8d5`)*
   - **Setup:** Non-git `project = mock_vault["home"] / "proj"` with `.kpin` pointing to `mock_vault`; `mock_vault["db"].unlink()` to trigger a `FAIL`; `monkeypatch.chdir(project)`.
   - **Run:** `bare = run_cli(["scan"])` and `audit = run_cli(["scan", "audit"])`.
   - **Exact assertions:**
     - `assert bare["rc"] == 1`
     - `assert bare["err"] == ""`
     - `assert bare == audit`
     - `assert "FAIL: vault database missing" in bare["out"]`
   - **One-line mutation that fails it:** Change `return fail` to `return 0` at `kpin/cli.py:934` (breaks `bare["rc"] == 1`) or remove `p.set_defaults(...)` at `kpin/cli.py:1627` (raises `AttributeError`).

3. **`test_scan_bare_matches_audit_git_fail`** *(TDD — fails on `d4ba8d5`)*
   - **Setup:** Git-initialized `project = mock_vault["home"] / "proj"` with `.kpin` tracked via `git add .kpin`; `monkeypatch.chdir(project)`.
   - **Run:** `bare = run_cli(["scan"])` and `audit = run_cli(["scan", "audit"])`.
   - **Exact assertions:**
     - `assert bare["rc"] == 1`
     - `assert bare["err"] == ""`
     - `assert bare == audit`
     - `assert ".kpin is tracked in git" in bare["out"]`
   - **One-line mutation that fails it:** Change `fail = 1` to `fail = 0` at `kpin/cli.py:910` (breaks `bare["rc"] == 1`) or remove `p.set_defaults(...)` at `kpin/cli.py:1627` (raises `AttributeError`).

4. **`test_scan_bare_no_vault_matches_audit`** *(TDD — fails on `d4ba8d5`)*
   - **Setup:** `isolated_env` (no `.kpin` in CWD, `KPIN_CONFIG=""`).
   - **Run:** `bare = run_cli(["scan"])` and `audit = run_cli(["scan", "audit"])`.
   - **Exact assertions:**
     - `assert bare["rc"] == 1`
     - `assert bare["out"] == ""`
     - `assert bare == audit`
     - `assert "No vault configured" in bare["err"]`
   - **One-line mutation that fails it:** Change `project=None` to `project="mock"` in `p.set_defaults(...)` at `kpin/cli.py:1627` (changes error to `"Project 'mock' not in registry"`, breaking `bare == audit` and `"No vault configured" in bare["err"]`).

5. **`test_scan_audit_silent_still_hides_skip`** *(regression guard for D2/D3)*
   - **Setup:** Non-git `project = mock_vault["home"] / "proj"` with `.kpin`; `monkeypatch.chdir(project)`.
   - **Run:** `loud = run_cli(["scan", "audit"])` and `quiet = run_cli(["scan", "audit", "--silent"])`.
   - **Exact assertions:**
     - `assert loud["rc"] == 0`
     - `assert "SKIP: not a git repo" in loud["out"]`
     - `assert quiet["rc"] == 0`
     - `assert "SKIP" not in quiet["out"]`
     - `assert "OK: vault database present" in quiet["out"]`
   - **One-line mutation that fails it:** Change `if not args.silent:` to `if True:` at `kpin/cli.py:904` (leaks `SKIP` into `quiet["out"]`).

6. **`test_scan_usage_errors_not_masked`** *(regression guard for D5)*
   - **Setup:** `isolated_env`.
   - **Run & exact assertions:**
     - `r = run_cli(["scan", "bogus"])` → `assert r["rc"] == 2` and `assert "invalid choice" in r["err"]`
     - `r = run_cli(["scan", "--silent"])` → `assert r["rc"] == 2` and `assert "unrecognized arguments" in r["err"]`
     - `r = run_cli(["scan", "--project", "mock"])` → `assert r["rc"] == 2` and `assert "invalid choice" in r["err"]`
     - `r = run_cli(["scan", "--config", str(isolated_env["cfg_file"])])` → `assert r["rc"] == 2` and `assert "invalid choice" in r["err"]`
     - `r = run_cli(["scan", "history", "--silent"])` → `assert r["rc"] == 2` and `assert "unrecognized arguments" in r["err"]`
     - `r = run_cli(["scan", "--silent", "history"])` → `assert r["rc"] == 2` and `assert "unrecognized arguments" in r["err"]`
   - **One-line mutation that fails it:** Add `p.add_argument("--silent", action="store_true")` on the `scan` subparser at `kpin/cli.py:1627` (causes `["scan", "--silent"]` and `["scan", "--silent", "history"]` to stop exiting `2`).

7. **`test_scan_history_unaffected_by_scan_defaults`** *(regression guard for D2 & `history` noun)*
   - **Setup:** `isolated_env`, write `"kpin add attribute API_KEY leaked-val\n"` to `isolated_env["home"] / ".bash_history"`, `monkeypatch.setattr("pathlib.Path.home", lambda: isolated_env["home"])`.
   - **Run:** `r = run_cli(["scan", "history", "--shell", "bash"])`.
   - **Exact assertions:**
     - `assert r["rc"] == 1`
     - `assert "WARN" in r["out"]`
     - `assert "leaked-val" not in r["out"]`
     - `assert "kpin add attribute API_KEY ***" in r["out"]`
   - **One-line mutation that fails it:** Change `if args.scan_kind == "history":` to `if False:` at `kpin/cli.py:873` (routes `scan history` to `cmd_scan_audit`, failing `"WARN" in r["out"]` and `"kpin add attribute API_KEY ***" in r["out"]`).

---

## Acceptance criteria

1. **D1 (Bare `kpin scan` runs the audit):** In a throwaway home (`HOME=$(mktemp -d)`) inside a directory with an initialized `.kpin`, running bare `kpin scan` exits `0` on a healthy vault and `1` on a vault with a `FAIL`, with zero tracebacks and stdout/stderr byte-for-byte identical to `kpin scan audit`.
2. **D2 (Nothing else changes):** `kpin scan audit` (including `--silent`, `--project`, `--config`), `kpin scan history` (including `--shell`), their exit codes and output text, and all other verbs (`add`, `get`, `list`, `rm`, `mv`, `init`, `config`, `status`, `env`, `run`, `validate`, `help`) behave identically to `d4ba8d5`. Only `kpin/cli.py` and `tests/test_scan.py` are modified.
3. **D3 (TDD):** The new bare-`scan` tests in `tests/test_scan.py` are written first and observed failing on `d4ba8d5` with `AttributeError: 'Namespace' object has no attribute 'project'`, then pass after adding the 1-line fix; tests verify output and exit-code parity between `kpin scan` and `kpin scan audit` on both a clean vault and a `FAIL` vault, and verify `kpin scan audit --silent` still hides `SKIP`.
4. **D4 (No version bump, no tag, no README edit):** `git diff --name-only` shows zero changes to `pyproject.toml`, `README.md`, or `kpin/__init__.py`; no git tags are created.
5. **D5 (Fix the cause, not the symptom):** `cmd_scan` and `cmd_scan_audit` contain no `try/except AttributeError` or `getattr` workaround; the fix is `p.set_defaults(silent=False, project=None, config=None)` on the `scan` subparser in `kpin/cli.py`, and invalid invocations (`kpin scan bogus`, `kpin scan --silent`, `kpin scan --project X`, `kpin scan --config Y`, `kpin scan history --silent`, `kpin scan --silent history`) all exit `2`.
6. **Full suite passes:** `cd /home/tars/Projects/kpin-scan-fix && uv run pytest -q` passes 100% (149 existing + 7 new = 156 tests) with no writes to `~/ai`, `~/.config/kpin`, `~/.kpin`, or `~/.keys`.

---

## Non-goals

- **`kpin config show` duplicate `clean_env_extra=`** (`kpin/cli.py:41`: `SETTING_KEYS = tuple(DEFAULT_SETTINGS) + ("clean_env_extra",)`): recorded in `defects/scan-verb-crash.md` as a separate cosmetic loose end; explicitly out of scope.
- **`kpin rm password` bad suggestion** (`kpin/cli.py:1155`: suggests `kpin add password ""` instead of `kpin add password --value ""`): recorded in `defects/scan-verb-crash.md` as a separate cosmetic loose end; explicitly out of scope.
- **Accepting `--silent` / `--project` / `--config` on bare `kpin scan`:** Deliberately kept as exit-2 usage errors so this fix stays minimal and cannot swallow invalid flags like `kpin scan --silent history`. If bare-form flags are ever wanted to match `specs/scan.md:35`, that is a separate design decision.
- **Version bump, git tag, `pyproject.toml` edits, or `README.md` edits:** Explicitly excluded by D4.
- **Changes to any other verb (`add`, `get`, `list`, `rm`, `mv`, etc.):** Verified none crash on bare invocation; untouched per D2.
- **Vault / memory note updates (`~/ai/memory/...`):** Read-only for this loop; updating `defects/scan-verb-crash.md` or `specs/scan.md` happens outside this worktree change.

---

## Risks

1. **Omitting `silent=False` from `set_defaults` (hidden inside git repos):** If the implementer only sets `project=None, config=None` and forgets `silent=False`, bare `kpin scan` appears to work inside a git repo (including the `kpin` checkout itself!) because `kpin/cli.py:904` (`if not args.silent:`) only executes when `_is_git_repo` is `False`, and then crashes with `AttributeError: ... 'silent'` in any non-git directory. **Mitigation:** `test_scan_bare_matches_audit_clean_vault` runs in a non-git temp dir and asserts `"SKIP: not a git repo" in bare["out"]`.
2. **Silently swallowing a real usage error:** Choosing `p.add_argument("--silent", ...)` instead of `p.set_defaults(...)` would silently accept `kpin scan --silent history` and ignore `--silent`. **Mitigation:** Use `p.set_defaults(...)` only, and lock it in with `test_scan_usage_errors_not_masked`.
3. **Changing `scan audit` output or `--silent` behaviour:** If `set_defaults` somehow conflicted with `audit`'s `--silent` / `--project` / `--config` flags, `audit` could silently drop flags or flip `SKIP` visibility. **Mitigation:** Verified CPython `argparse` precedence (`self._defaults` applies before child parser actions) and covered by `test_scan_audit_silent_still_hides_skip` plus all 9 existing `test_scan_audit_*` tests (which pass `--config` and `--silent` on `scan audit`).
4. **Breaking the `history` noun:** Setting `scan_kind="audit"` in `set_defaults` is unnecessary and risky if misunderstood, and `args.silent=False` will now exist on `scan history`'s `Namespace`. `cmd_scan_history` (`kpin/cli.py:1058-1072`) only reads `args.shell` and ignores `args.silent`; `--silent` remains rejected at parse time on `scan history`. **Mitigation:** Do not set `scan_kind` in `set_defaults`, keep `cmd_scan` checking `if args.scan_kind == "history":`, and cover with `test_scan_history_unaffected_by_scan_defaults` + `test_scan_usage_errors_not_masked` + all 11 existing `test_scan_history_*` tests.
5. **Minor spec wording drift (`specs/scan.md:35`):** `specs/scan.md:35` sketches `kpin scan [--silent] [--project NAME] [--config PATH]`, whereas the CLI since `4b3382f` only accepts those flags after `audit` (`kpin scan audit --silent ...`). Leaving bare-form flags as exit-2 keeps `specs/cli.md` ("flags follow the arguments") and D2 intact; flag this discrepancy for a future vault-doc cleanup if desired, without changing scope here.
