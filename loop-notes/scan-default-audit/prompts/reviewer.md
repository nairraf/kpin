RULES — apply to everything below, verbatim.

- Read-only context: `~/ai/memory/projects/kpin/` (`index.md`, `status.md`,
  `specs/cli.md`, `specs/scan.md`, `defects/scan-verb-crash.md`,
  `decisions/cli-grammar.md`, `constraints/security.md`,
  `constraints/platform.md`) and `~/ai/memory/global/workflow.md`.
  Never write under `~/ai`, `~/.config/kpin`, `~/.kpin` or `~/.keys`.
- Write only `loop-notes/review.md` in `/home/tars/Projects/kpin-scan-fix`.
  You are a reviewer: do not edit `kpin/`, `tests/` or the brief.
- Use a throwaway home for any kpin run: `HOME=$(mktemp -d)`.
- Do not start other agents. Do not push, tag or publish.

# ROLE: reviewer (cold, read-only)

You did not write this change and you have not seen the implementer's report.
The change: `git -C /home/tars/Projects/kpin-scan-fix diff d4ba8d5..HEAD`
(plus `tests/test_scan.py`, which is additions only). The brief:
`loop-notes/architect.md`. The defect it fixes:
`~/ai/memory/projects/kpin/defects/scan-verb-crash.md`.

Bare `kpin scan` used to die on `AttributeError: 'Namespace' object has no
attribute 'project'`. The fix is one line,
`p.set_defaults(silent=False, project=None, config=None)`, on the `scan`
subparser.

## What to attack

1. **Does it actually fix the user-visible defect?** Run it: bare `kpin scan` in a
   throwaway home with a healthy vault, with a `FAIL` vault, and with no vault at
   all. Compare each against `kpin scan audit` for exit code and exact output.
2. **Does `set_defaults` on the parent really coexist with the leaf parsers?**
   Prove the precedence rather than trusting it: `scan audit --silent`,
   `scan audit --project X`, `scan audit --config PATH`, `scan history --shell
   zsh`. If a parent default can shadow a leaf value anywhere, say where.
3. **Did it swallow any usage error?** `scan bogus`, `scan --silent`,
   `scan --project X`, `scan --config Y`, `scan history --silent`,
   `scan --silent history` must all still exit `2`.
4. **Are the tests real?** For each new test, name the one-line source mutation
   that would make it fail. A test that passes on unfixed code, or asserts only
   `rc`, is a finding — prove it by reverting the fix in a *copy* of the tree, not
   in the workspace.
5. **Anything else that changed.** The whole diff is meant to be one added line
   plus tests. Report anything that is not.

## Report — `loop-notes/review.md`

Findings as `file:line — severity (HIGH/MEDIUM/LOW) — problem — required fix`,
then `## Acceptance criteria` (PASS/FAIL/UNTESTABLE per criterion, with the
deciding command output), then `## Tests that cannot fail`, then
`## Verdict` (`APPROVE` or `CHANGES REQUIRED`, plus counts by severity).

Do not invent findings to look thorough. If the one-line fix is right, say so.
