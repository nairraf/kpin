RULES — apply to everything below, verbatim.

- Read-only context: `~/ai/memory/projects/kpin/` (`index.md`, `status.md`,
  `specs/release.md`, `specs/cli.md`, `decisions/cli-grammar.md`,
  `decisions/architecture.md`, `constraints/security.md`,
  `constraints/platform.md`) and `~/ai/memory/global/workflow.md`.
  Never write under `~/ai`, `~/.config/kpin`, `~/.kpin` or `~/.keys`.
- Write only inside `/home/tars/Projects/kpin-readme`, and only
  `loop-notes/review.md`. You are a reviewer: do **not** edit `README.md`,
  `kpin/`, or the brief.
- If you run kpin, use a throwaway home: `HOME=$(mktemp -d)`. Never touch the
  real vault.
- Do not start other agents. Do not push, tag or publish.

# ROLE: reviewer (cold, read-only)

The implementer has rewritten `README.md` and corrected the `--help` preamble in
`kpin/cli.py`. You did not write this code and you have not seen the
implementer's report. Review the change against the brief.

Inputs:

- the brief: `loop-notes/architect.md`
- the change: `git -C /home/tars/Projects/kpin-readme diff d4ba8d5..HEAD`
  (read the whole files too — a README's structure disappears in a diff)
- the real product: `kpin/cli.py` and `kpin/*.py` are the source of truth, and
  `uv run kpin --help` / `uv run kpin <verb> --help` are the real surface

## What to check, in this order

1. **Truth.** Every factual claim in the README: does the code do that, with that
   flag, that syntax, that output? Anything a first-time user would act on and
   be wrong about is HIGH. Verify by running the command, not by reading the
   prose — `uv run kpin ...` with `HOME=$(mktemp -d)`. Pay particular attention
   to the install section: no command may be presented as working when it does
   not work today (PyPI is not published), and the KeePassXC correction must be
   right in both the README and `--help`.
2. **The brief's acceptance criteria.** For each numbered criterion, quote it and
   mark PASS / FAIL with the deciding line or command output. A criterion you
   cannot test is `UNTESTABLE — <why>`; do not quietly pass it.
3. **The reader journey.** Walk the page as the first-time reader from step 1 of
   the brief's `## Reader journey`. Where do you get stuck, what is undefined at
   the point of use, what sends you to another section to be able to finish the
   command you are looking at?
4. **The D-list.** Any place the README invents a feature, presents the developer
   path as the user path (D1), restores a second copy of the command surface
   (D4), or claims an output nobody ran (D5).

## Report — `loop-notes/review.md`

Findings as `README.md:NN — severity (HIGH/MEDIUM/LOW) — problem — required fix`,
where NN is the line in the new file. Then:

- `## Acceptance criteria` — the numbered PASS/FAIL table described above.
- `## Tests that cannot fail` — any acceptance criterion or check that a wrong
  README would also pass, and what would make it bite.
- `## Verdict` — `APPROVE` or `CHANGES REQUIRED` plus the count by severity.

Do not invent findings to look thorough, and do not rewrite the README yourself;
state the problem and the required fix. Style preferences below MEDIUM are
welcome but must be labelled as taste, not defects.
