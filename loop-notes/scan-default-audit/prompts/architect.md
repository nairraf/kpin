RULES — apply to everything below, verbatim.

- Read-only context: `~/ai/memory/projects/kpin/` (`index.md`, `status.md`,
  `specs/cli.md`, `specs/scan.md`, `defects/scan-verb-crash.md`,
  `decisions/cli-grammar.md`, `constraints/security.md`,
  `constraints/platform.md`) and `~/ai/memory/global/workflow.md`.
  Never write under `~/ai`, `~/.config/kpin`, `~/.kpin` or `~/.keys`.
- Write only inside `/home/tars/Projects/kpin-scan-fix`.
- Tests: `cd /home/tars/Projects/kpin-scan-fix && uv run pytest -q` — 149 tests,
  about 4.5 minutes. Run once at the end, and run the single test file you add
  while iterating (`uv run pytest tests/<file>.py -q`).
- Any kpin command you run needs a throwaway home: `HOME=$(mktemp -d)`.
- Do not start other agents. Do not push, tag, publish or open a PR.

# ROLE: architect (small change)

The worktree is `kpin` at `d4ba8d5` on branch `scan-default-audit`. The defect is
`~/ai/memory/projects/kpin/defects/scan-verb-crash.md`: bare `kpin scan` dies on
a Python traceback.

```text
$ kpin scan
    config = resolve_config(args.project, args.config)
AttributeError: 'Namespace' object has no attribute 'project'
```

`kpin scan --help` advertises `audit` as `check vault/keyfile/.kpin/git hygiene
(default)`, so the default noun the help promises is the one that crashes.
Reproduce it yourself first in a throwaway home — do not take the symptom from
this brief.

## Frozen decisions — do not relitigate

- **D1. Bare `kpin scan` runs the audit.** That is what `--help` already
  promises, and pre-v9 muscle memory and scripts call `kpin scan`. Do not turn
  it into a usage error, and do not require the noun.
- **D2. Nothing else changes.** `kpin scan audit`, `kpin scan history`, `--silent`,
  `--shell`, the exit codes and the output text stay exactly as they are. Other
  verbs that require a noun must keep behaving as they do now — find out what
  `kpin add`, `kpin rm`, `kpin list` do with no noun today, and if any of them
  also crashes on a bare invocation, say so in the brief as a separate finding.
  Fix only `scan` unless the same one-line cause covers them, in which case say
  so explicitly and keep the fix no larger than that.
- **D3. TDD.** A failing test first: the test must fail on the current code with
  the traceback (or the specific bad behaviour), then pass after the fix. The
  brief must name the exact assertions, including that `kpin scan` and
  `kpin scan audit` produce the same output and the same exit code on a clean
  vault and on a vault with a `FAIL`, and that `--silent` still hides `SKIP`.
- **D4. No version bump, no tag, no README edit.** The README already documents
  `kpin scan audit`; if it becomes worth a sentence that bare `scan` works,
  that is a follow-up, not this change. Do not touch `pyproject.toml`.
- **D5. Fix the cause, not the symptom.** Do not wrap the handler in a
  `try/except AttributeError`. The missing attributes exist only because the
  leaf subparsers are the ones that define `--project`/`--config`; the brief must
  say which mechanism you chose (e.g. defaults set on the `scan` subparser,
  aliasing to the audit handler, `nargs` handling) and why it cannot mask a
  genuine usage error, and what happens to `kpin scan --silent` (today an
  unknown-flag usage error — state whether that changes).

## Deliverable: `loop-notes/architect.md`

1. `## Context read` — each note read → what it constrained; skipped → why.
2. `## Reproduction` — the command and the real traceback, from your own run.
3. `## Fix` — the mechanism, the exact code shape (file:line), and why it is
   minimal. Include what happens with `--silent`, `--project`, `--config` on the
   bare form.
4. `## Test plan` — the test file, each test's name, the exact assertion, and the
   one-line source mutation that would make each test fail. TDD order: the test
   that fails on `d4ba8d5` first.
5. `## Acceptance criteria` — numbered and testable, quoting D1-D5.
6. `## Non-goals` — including the two cosmetic loose ends recorded in the defect
   note (`config show` duplicate `clean_env_extra=`, `rm password`'s bad
   suggestion): they are separate, and are not part of this change.
7. `## Risks` — ways this fix could be wrong (silently swallowing a real usage
   error, changing `scan audit` output, breaking the `history` noun).

Write only `loop-notes/architect.md`. No code.
