RULES — apply to everything below, verbatim.

- Read-only context: `~/ai/memory/projects/kpin/` (`index.md`, `status.md`,
  `specs/release.md`, `specs/cli.md`, `decisions/cli-grammar.md`,
  `decisions/architecture.md`, `constraints/security.md`,
  `constraints/platform.md`, plus a recursive search of `specs/`, `decisions/`,
  `constraints/` for anything else binding) and `~/ai/memory/global/workflow.md`.
  Never write under `~/ai`, `~/.config/kpin`, `~/.kpin` or `~/.keys`.
- Write only inside `/home/tars/Projects/kpin-readme`.
- Run every kpin example with a throwaway home: `HOME=$(mktemp -d)`.
- Do not start other agents. Do not push, tag, publish or open a PR.

# ROLE: brief reviewer (before any code exists)

Read `loop-notes/architect.md` and nothing else in the workspace except what you
need to judge it: `README.md`, `kpin/cli.py`, and the vault notes above (including
the `## Context read` manifest, which you must audit — any `constraints/` or
`decisions/` note whose subject this change touches but the brief never names is
a finding).

Your one question is **"what does this brief not cover?"** This is the cheapest
gate in the loop: defects that cost a whole remediation round are usually absent
from the brief, invisible in a diff for weeks, and no later reviewer will ask.

Look for, at minimum:

- **A reader case with no path in the brief.** Windows users (the tool claims
  three platforms), someone upgrading from an older kpin, someone whose vault
  keyfile is lost, someone who only ever uses `kpin run` from a script or CI,
  someone reading on GitHub mobile, someone who wants to uninstall.
- **Claims that will be written but cannot be checked**, or checks listed in
  `## Claims to verify` that do not actually verify the claim (e.g. "run
  `--help`" where the claim is about behaviour).
- **Contradictions between sections** of the brief — a section whose purpose
  restates another's, a word budget that cannot hold the content promised,
  an acceptance criterion that duplicates or contradicts another.
- **Acceptance criteria that cannot fail** — "the README is clear" style, or
  criteria a wrong README would still pass.
- **The D-list being quietly widened or narrowed**: any place the brief invents
  a feature, a flag, a release step, or drops one of D1-D6.

Write `loop-notes/brief-review.md`:

1. `## Context read audit` — named notes the brief missed, if any.
2. Findings as `file:line — severity (HIGH/MEDIUM/LOW) — gap — what to add`.
   `file:line` means `loop-notes/architect.md:NN`.
3. `## Verdict` — one line: `APPROVE AS-IS` or `NEEDS REVISION`, with the count
   by severity.

Do not rewrite the brief, do not propose an alternative structure wholesale, and
do not invent findings to look thorough: an empty findings list is a valid
answer if the brief really covers the cases.
