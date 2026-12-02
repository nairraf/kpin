RULES — apply to everything below, verbatim.

- Read-only context: `~/ai/memory/projects/kpin/` (`index.md`, `status.md`,
  `specs/cli.md`, `specs/scan.md`, `defects/scan-verb-crash.md`,
  `decisions/cli-grammar.md`, `constraints/security.md`,
  `constraints/platform.md`) and `~/ai/memory/global/workflow.md`.
  Never write under `~/ai`, `~/.config/kpin`, `~/.kpin` or `~/.keys`.
- Write only inside `/home/tars/Projects/kpin-scan-fix`. Scope: `kpin/cli.py`
  (one added line in `build_parser`) and `tests/test_scan.py`. Nothing else.
- Tests: `cd /home/tars/Projects/kpin-scan-fix && uv run pytest -q` — 149 tests,
  about 4.5 minutes; run the single file while iterating.
- Do not start other agents. Do not push, tag, publish or open a PR.

# ROLE: implementer

Read `loop-notes/architect.md` (the brief). It is already adjudicated — the fix
is `p.set_defaults(silent=False, project=None, config=None)` on the `scan`
subparser in `kpin/cli.py:build_parser`, plus seven tests in `tests/test_scan.py`.

## Order of work — TDD, and prove it

1. Write the four new bare-`scan` tests first, **run them on the unfixed code**,
   and record the real failure output (`AttributeError: 'Namespace' object has no
   attribute 'project'`) in `loop-notes/coder.md`. A test that was never seen red
   is a guess, not a test.
2. Add the one-line fix. Re-run; the same tests pass.
3. Add the three regression guards (silent, usage errors not masked, history
   unaffected).
4. Run the full suite once at the end.

## Constraints from the brief that matter most

- Do **not** add `--silent` / `--project` / `--config` as real arguments on the
  `scan` subparser. That is the trap: it silently accepts `kpin scan --silent
  history` and swallows a usage error. `set_defaults` only.
- Do **not** set `scan_kind` in `set_defaults`; `cmd_scan` must keep deciding
  between audit and history itself.
- No `try/except AttributeError`, no `getattr(args, ..., None)` in the handlers.
- Do not touch `pyproject.toml`, `README.md`, `kpin/__init__.py`, the version, or
  tags.

## Report — `loop-notes/coder.md`

- The failing run (verbatim output, all four tests red) **before** the fix, and
  the passing run after.
- The brief's acceptance criteria with evidence for each, including the
  byte-for-byte parity check between `kpin scan` and `kpin scan audit` in a
  throwaway `HOME=$(mktemp -d)` — run it, do not infer it from the tests.
- Confirmation that every invalid form still exits 2: `scan bogus`,
  `scan --silent`, `scan --project X`, `scan --config Y`,
  `scan history --silent`, `scan --silent history`.
- The full-suite summary line and `git diff --stat`.
- Anything the brief got wrong, reported rather than worked around.
