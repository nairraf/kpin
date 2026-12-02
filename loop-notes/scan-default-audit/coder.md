# Coder Report: Bare `kpin scan` Default-Audit Fix

- **Worktree / branch:** `/home/tars/Projects/kpin-scan-fix` on `scan-default-audit`
- **Brief:** `loop-notes/architect.md` (adjudicated)
- **Scope kept:** `kpin/cli.py` (one added line in `build_parser`) and `tests/test_scan.py` only.
- **Not done:** no push, tag, PR, version bump, `pyproject.toml`/`README.md`/`kpin/__init__.py` edit. No writes under `~/ai`, `~/.config/kpin`, `~/.kpin`, or `~/.keys`.

---

## 1. Red first: four bare-`scan` tests on the unfixed code

The four TDD tests were written before the fix and run with:

```bash
cd /home/tars/Projects/kpin-scan-fix && uv run pytest tests/test_scan.py -q -k "scan_bare"
```

Verbatim output (exit `1`; all four red, each with the same real traceback):

```text
FFFF                                                                     [100%]
=================================== FAILURES ===================================
___________________ test_scan_bare_matches_audit_clean_vault ___________________

isolated_env = {'home': PosixPath('/tmp/pytest-of-tars/pytest-34/test_scan_bare_matches_audit_c0/home'), 'vault_dir': PosixPath('/tmp...g_file': PosixPath('/tmp/pytest-of-tars/pytest-34/test_scan_bare_matches_audit_c0/home/.config/kpin/config.json'), ...}
mock_vault = {'home': PosixPath('/tmp/pytest-of-tars/pytest-34/test_scan_bare_matches_audit_c0/home'), 'vault_dir': PosixPath('/tmp...g_file': PosixPath('/tmp/pytest-of-tars/pytest-34/test_scan_bare_matches_audit_c0/home/.config/kpin/config.json'), ...}
monkeypatch = <_pytest.monkeypatch.MonkeyPatch object at 0x71775bfc2360>

    def test_scan_bare_matches_audit_clean_vault(isolated_env, mock_vault, monkeypatch):
        project = mock_vault["home"] / "proj"
        _write_local(project, mock_vault)
        monkeypatch.chdir(project)
>       bare = run_cli(["scan"])
               ^^^^^^^^^^^^^^^^^

/home/tars/Projects/kpin-scan-fix/tests/test_scan.py:313: 
_ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ 
/home/tars/Projects/kpin-scan-fix/tests/helpers.py:49: in run_cli
    rc = cli.dispatch(parsed)
         ^^^^^^^^^^^^^^^^^^^^
/home/tars/Projects/kpin-scan-fix/kpin/cli.py:1657: in dispatch
    return handler(args)
           ^^^^^^^^^^^^^
/home/tars/Projects/kpin-scan-fix/kpin/cli.py:875: in cmd_scan
    return cmd_scan_audit(args)
           ^^^^^^^^^^^^^^^^^^^^
_ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ 

args = Namespace(command='scan', scan_kind=None)

    def cmd_scan_audit(args) -> int:
>       config = resolve_config(args.project, args.config)
                                ^^^^^^^^^^^^
E       AttributeError: 'Namespace' object has no attribute 'project'

/home/tars/Projects/kpin-scan-fix/kpin/cli.py:879: AttributeError
_____________________ test_scan_bare_matches_audit_on_fail _____________________

isolated_env = {'home': PosixPath('/tmp/pytest-of-tars/pytest-34/test_scan_bare_matches_audit_o0/home'), 'vault_dir': PosixPath('/tmp...g_file': PosixPath('/tmp/pytest-of-tars/pytest-34/test_scan_bare_matches_audit_o0/home/.config/kpin/config.json'), ...}
mock_vault = {'home': PosixPath('/tmp/pytest-of-tars/pytest-34/test_scan_bare_matches_audit_o0/home'), 'vault_dir': PosixPath('/tmp...g_file': PosixPath('/tmp/pytest-of-tars/pytest-34/test_scan_bare_matches_audit_o0/home/.config/kpin/config.json'), ...}
monkeypatch = <_pytest.monkeypatch.MonkeyPatch object at 0x71775bfef4d0>

    def test_scan_bare_matches_audit_on_fail(isolated_env, mock_vault, monkeypatch):
        project = mock_vault["home"] / "proj"
        _write_local(project, mock_vault)
        mock_vault["db"].unlink()
        monkeypatch.chdir(project)
>       bare = run_cli(["scan"])
               ^^^^^^^^^^^^^^^^^

/home/tars/Projects/kpin-scan-fix/tests/test_scan.py:329: 
_ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ 
/home/tars/Projects/kpin-scan-fix/tests/helpers.py:49: in run_cli
    rc = cli.dispatch(parsed)
         ^^^^^^^^^^^^^^^^^^^^
/home/tars/Projects/kpin-scan-fix/kpin/cli.py:1657: in dispatch
    return handler(args)
           ^^^^^^^^^^^^^
/home/tars/Projects/kpin-scan-fix/kpin/cli.py:875: in cmd_scan
    return cmd_scan_audit(args)
           ^^^^^^^^^^^^^^^^^^^^
_ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ 

args = Namespace(command='scan', scan_kind=None)

    def cmd_scan_audit(args) -> int:
>       config = resolve_config(args.project, args.config)
                                ^^^^^^^^^^^^
E       AttributeError: 'Namespace' object has no attribute 'project'

/home/tars/Projects/kpin-scan-fix/kpin/cli.py:879: AttributeError
____________________ test_scan_bare_matches_audit_git_fail _____________________

isolated_env = {'home': PosixPath('/tmp/pytest-of-tars/pytest-34/test_scan_bare_matches_audit_g0/home'), 'vault_dir': PosixPath('/tmp...g_file': PosixPath('/tmp/pytest-of-tars/pytest-34/test_scan_bare_matches_audit_g0/home/.config/kpin/config.json'), ...}
mock_vault = {'home': PosixPath('/tmp/pytest-of-tars/pytest-34/test_scan_bare_matches_audit_g0/home'), 'vault_dir': PosixPath('/tmp...g_file': PosixPath('/tmp/pytest-of-tars/pytest-34/test_scan_bare_matches_audit_g0/home/.config/kpin/config.json'), ...}
monkeypatch = <_pytest.monkeypatch.MonkeyPatch object at 0x71775befe9c0>

    def test_scan_bare_matches_audit_git_fail(isolated_env, mock_vault, monkeypatch):
        project = mock_vault["home"] / "proj"
        _write_local(project, mock_vault)
        _init_git(project)
        _git(project, "add", ".kpin")
        monkeypatch.chdir(project)
>       bare = run_cli(["scan"])
               ^^^^^^^^^^^^^^^^^

/home/tars/Projects/kpin-scan-fix/tests/test_scan.py:343: 
_ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ 
/home/tars/Projects/kpin-scan-fix/tests/helpers.py:49: in run_cli
    rc = cli.dispatch(parsed)
         ^^^^^^^^^^^^^^^^^^^^
/home/tars/Projects/kpin-scan-fix/kpin/cli.py:1657: in dispatch
    return handler(args)
           ^^^^^^^^^^^^^
/home/tars/Projects/kpin-scan-fix/kpin/cli.py:875: in cmd_scan
    return cmd_scan_audit(args)
           ^^^^^^^^^^^^^^^^^^^^
_ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ 

args = Namespace(command='scan', scan_kind=None)

    def cmd_scan_audit(args) -> int:
>       config = resolve_config(args.project, args.config)
                                ^^^^^^^^^^^^
E       AttributeError: 'Namespace' object has no attribute 'project'

/home/tars/Projects/kpin-scan-fix/kpin/cli.py:879: AttributeError
____________________ test_scan_bare_no_vault_matches_audit _____________________

isolated_env = {'home': PosixPath('/tmp/pytest-of-tars/pytest-34/test_scan_bare_no_vault_matche0/home'), 'vault_dir': PosixPath('/tmp...g_file': PosixPath('/tmp/pytest-of-tars/pytest-34/test_scan_bare_no_vault_matche0/home/.config/kpin/config.json'), ...}

    def test_scan_bare_no_vault_matches_audit(isolated_env):
>       bare = run_cli(["scan"])
               ^^^^^^^^^^^^^^^^^

/home/tars/Projects/kpin-scan-fix/tests/test_scan.py:352: 
_ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ 
/home/tars/Projects/kpin-scan-fix/tests/helpers.py:49: in run_cli
    rc = cli.dispatch(parsed)
         ^^^^^^^^^^^^^^^^^^^^
/home/tars/Projects/kpin-scan-fix/kpin/cli.py:1657: in dispatch
    return handler(args)
           ^^^^^^^^^^^^^
/home/tars/Projects/kpin-scan-fix/kpin/cli.py:875: in cmd_scan
    return cmd_scan_audit(args)
           ^^^^^^^^^^^^^^^^^^^^
_ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ 

args = Namespace(command='scan', scan_kind=None)

    def cmd_scan_audit(args) -> int:
>       config = resolve_config(args.project, args.config)
                                ^^^^^^^^^^^^
E       AttributeError: 'Namespace' object has no attribute 'project'

/home/tars/Projects/kpin-scan-fix/kpin/cli.py:879: AttributeError
=========================== short test summary info ============================
FAILED tests/test_scan.py::test_scan_bare_matches_audit_clean_vault - Attribu...
FAILED tests/test_scan.py::test_scan_bare_matches_audit_on_fail - AttributeEr...
FAILED tests/test_scan.py::test_scan_bare_matches_audit_git_fail - AttributeE...
FAILED tests/test_scan.py::test_scan_bare_no_vault_matches_audit - AttributeE...
4 failed, 20 deselected in 4.91s
```

Real failure reproduced: `AttributeError: 'Namespace' object has no attribute 'project'` with `args = Namespace(command='scan', scan_kind=None)`.

## 2. Green after the one-line fix

Fix applied (`kpin/cli.py`, immediately after the `scan` subparser is created):

```python
    p.set_defaults(silent=False, project=None, config=None)
```

Same command, after the fix:

```text
....                                                                     [100%]
4 passed, 23 deselected in 4.61s
```

(The deselect count is 23 on the final tree because the three regression guards were added afterwards; the four tests above are the same four.)

---

## 3. Regression guards added

- `test_scan_audit_silent_still_hides_skip` — `scan audit` still prints `SKIP: not a git repo`; `scan audit --silent` hides it while keeping the `OK` lines.
- `test_scan_usage_errors_not_masked` — all six invalid forms below still exit `2` with a usage error (in-process, via `run_cli`).
- `test_scan_history_unaffected_by_scan_defaults` — `scan history --shell bash` still WARNs, redacts, and exits `1`.

`tests/test_scan.py` alone: `27 passed in 32.67s`.

---

## 4. Acceptance criteria with evidence

### D1 — bare `kpin scan` runs the audit, parity with `kpin scan audit`

Run for real (not inferred from tests) in a throwaway `HOME`, in a non-git project with an initialized `.kpin`:

```bash
T=$(mktemp -d); export HOME="$T" XDG_CONFIG_HOME="$T/.config"; unset KPIN_CONFIG
mkdir -p "$T/proj"; cd "$T/proj"
.venv/bin/kpin init --project demo
.venv/bin/kpin scan       >bare.out   2>bare.err;  # exit captured
.venv/bin/kpin scan audit >audit.out  2>audit.err;
cmp bare.out audit.out && cmp bare.err audit.err
```

Result:

```text
healthy: bare=0 audit=0 parity=0
fail:    bare=1 audit=1 parity=0
```

- Healthy vault: both exit `0`; stdout and stderr are byte-for-byte identical (`cmp` exit `0`).
- After deleting the vault DB (`FAIL`): both exit `1`; stdout and stderr are byte-for-byte identical (`cmp` exit `0`).
- Zero tracebacks in both runs.

Healthy bare output:

```text
OK: vault database present: /tmp/tmp.3S1zrNAgKF/.kpin/demo.kdbx
OK: keyfile present: /tmp/tmp.3S1zrNAgKF/.keys/demo.key
OK: keyfile perms 600 (600)
SKIP: not a git repo — skipping git checks
```

FAIL bare output:

```text
FAIL: vault database missing: /tmp/tmp.3S1zrNAgKF/.kpin/demo.kdbx
OK: keyfile present: /tmp/tmp.3S1zrNAgKF/.keys/demo.key
OK: keyfile perms 600 (600)
SKIP: not a git repo — skipping git checks
```

### D2 — nothing else changes

- `kpin scan audit` including `--silent` / `--project` / `--config`: unchanged; `--silent` guard test passes and all 9 pre-existing audit tests pass.
- `kpin scan history` including `--shell`: unchanged; new guard test plus all 12 pre-existing history tests pass.
- `kpin scan --help`, `scan audit --help`, `scan history --help`: no flags added to `scan`; `set_defaults` registers no CLI surface.
- No other verb/handler touched. The only `kpin/cli.py` change is the added line.
- `scan_kind` was **not** set in `set_defaults`; `cmd_scan` still chooses audit vs. history itself.
- No `try/except AttributeError` and no `getattr(args, ..., None)` in `cmd_scan` / `cmd_scan_audit`.
- Modified files are exactly `kpin/cli.py` and `tests/test_scan.py` (see `git diff --name-only` below).

### D3 — TDD

Four bare-`scan` tests were written and observed red on the unfixed code with the exact `AttributeError` (section 1), then green after the one-line fix (section 2). They assert full `rc`/`out`/`err` parity with `kpin scan audit` on a clean vault, a missing-DB `FAIL` vault, a tracked-`.kpin` git `FAIL`, and a no-vault error. `--silent` hiding `SKIP` is guarded separately.

### D4 — no version bump / tag / README

`git diff --name-only` (below) lists only `kpin/cli.py` and `tests/test_scan.py`. `pyproject.toml`, `README.md`, and `kpin/__init__.py` are untouched. `git tag --points-at HEAD` printed nothing. No push/PR.

### D5 — cause, not symptom; every invalid form still exits `2`

Fix is exactly `p.set_defaults(silent=False, project=None, config=None)` on the `scan` subparser. No real `--silent` / `--project` / `--config` arguments were added to `scan`, so usage errors are not swallowed.

Verified against the final tree (real CLI, exit + first stderr line):

```text
kpin scan bogus                 -> EXIT=2 :: usage: kpin scan [-h] {audit,history} ...
kpin scan --silent              -> EXIT=2 :: kpin: error: unrecognized arguments: --silent
kpin scan --project X           -> EXIT=2 :: usage: kpin scan [-h] {audit,history} ...
kpin scan --config Y            -> EXIT=2 :: usage: kpin scan [-h] {audit,history} ...
kpin scan history --silent      -> EXIT=2 :: kpin: error: unrecognized arguments: --silent
kpin scan --silent history      -> EXIT=2 :: kpin: error: unrecognized arguments: --silent
```

(`scan bogus` / `--project X` / `--config Y` go on to `invalid choice: ... (choose from 'audit', 'history')` on the second stderr line.)

### D6 — full suite

```text
156 passed in 271.37s (0:04:31)
```

`git diff --stat`:

```text
 kpin/cli.py        |   1 +
 tests/test_scan.py | 105 +++++++++++++++++++++++++++++++++++++++++++++++++++++
 2 files changed, 106 insertions(+)
```

`git diff -- kpin/cli.py` is exactly the added `set_defaults` line; `tests/test_scan.py` is additions only.

---

## 5. Anything the brief got wrong / environment notes

- **Brief was accurate.** Root cause, one-line fix, all four red tests, the three guards, exit-2 forms, and the 156-test total all matched reality. Nothing had to be worked around.
- **Environment note (not a brief error):** the editing pipeline auto-formatted the edited Python files after each edit, which reflowed two unrelated pre-existing lines (`_resolve_value`'s multi-line `raise KpinError(...)` in `kpin/cli.py`, and a two-string concatenation in an existing history test). That would have violated the "one added line" scope. I restored both to their original formatting via a direct byte-level write after the last edit, so the final diff is exactly one added line in `kpin/cli.py` and test additions only. Semantics were never changed by the reflow, and the final full suite ran on the restored tree.
- **Spec drift confirmed, out of scope:** `specs/scan.md:35` sketches `kpin scan [--silent] [--project NAME] [--config PATH]`, but the shipped CLI requires those flags after `audit`. Per the brief this remains an exit-2 usage error on bare `scan`, keeping `specs/cli.md`'s "flags follow the arguments" rule. Flagged for a future vault-doc cleanup, not changed here.
- **Cosmetic loose ends deliberately untouched** (per brief non-goals): duplicate `clean_env_extra` in `SETTING_KEYS`, and the `kpin rm password` hint pointing at `kpin add password ""`.
