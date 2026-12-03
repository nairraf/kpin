RULES — apply to everything below, verbatim.

- Read-only context: `~/ai/memory/projects/kpin/` (`index.md`, `status.md`,
  `specs/cli.md`, `specs/release.md`, `constraints/security.md`,
  `constraints/platform.md`) and `~/ai/memory/global/workflow.md`.
- Write only `loop-notes/changelog-security-demo/review.md` in
  `/home/tars/Projects/kpin-docs`. Do not edit the generator, tests, docs, demo,
  README or workflow.
- Do not start other agents. Do not push, tag or open a PR.
- Demo tooling, if you need it: `/home/tars/.local/bin/asciinema`,
  `/home/tars/.local/bin/agg`. Never mutate the workspace to test — copy it
  (`git archive HEAD | tar -x -C "$TMP"`).

# ROLE: reviewer (cold, read-only)

You did not write this change and have not seen the implementer's report.
Change: `git -C /home/tars/Projects/kpin-docs diff cced977..HEAD` plus untracked
files (`git status --porcelain`). Brief:
`loop-notes/changelog-security-demo/architect.md`.

Three artefacts arrived together: a stdlib changelog generator with tests, a
`SECURITY.md`, and a recorded terminal demo wired into the README, plus extra
sdist guards in CI.

## Attack list

1. **Does the changelog drop or duplicate anything?** This is the failure nobody
   notices. From a clean export: run the generator, then independently list every
   commit with `git log --no-merges --format=%H` and prove each one either
   appears in `CHANGELOG.md` or belongs to a type the brief says is omitted.
   Count them. Then check the reverse: no hash appears twice, and the entry count
   under `Breaking Changes` for `55979a9` is exactly one with the right
   sub-bullet and no `149 tests pass.`.
2. **Idempotency and repeatability across environments.** Run the generator
   twice and compare `sha256sum`. Run it from a `git clone` at a different path,
   with `core.abbrev` set to 12, and with a fake SSH-style remote — the file must
   be byte-identical. Check the output has `\n` endings and one trailing newline.
3. **Tag boundaries.** The repo has no tags, so the tag logic is untested by real
   life. Build a small throwaway repo with `v0.1.0`, `v0.2.0`, `v0.10.0` and a
   non-semver tag, run the generator there, and check the ordering, the ranges
   and the compare links yourself — not through the implementer's tests.
4. **Are the tests real?** For each of the 13, name the one-line source mutation
   that makes it fail. A test that asserts only "a heading exists", or that
   passes against a stub, is a finding. Prove at least the four that pin subtle
   behaviour (breaking-footer extraction, `--no-merges`, `%H[:7]`,
   semver ordering) by mutating a copy.
5. **Is the demo honest and safe?** Read `demo/demo.sh` adversarially: could it
   touch a real vault (does it set `HOME` before resolving `kpin`, does the trap
   fire on error), does it type a real-looking secret, does the cast contain any
   `/home/` or `/Users/` path, and does the transcript actually show the value
   going into a child process without being printed? Then verify duration and
   GIF size yourself. If a claim in `demo/README.md` is unverifiable on this host
   (e.g. the macOS `agg` hash), say UNTESTABLE rather than PASS.
6. **Is `SECURITY.md` true?** Every factual claim against the code: `0600`
   keyfiles, "no network calls" (`grep` the package for `urllib`, `socket`,
   `requests`, `http`), the `--clean-env` and `--attach` behaviour, and the temp
   file lifetime. Anything aspirational or unverifiable is a finding. Confirm it
   contains no email address and no claim of a bounty or SLA.
7. **CI guards.** Replay the `package` job on a clean export and confirm it
   passes; then prove the new guards bite by adding `docs/x.gif` and
   `demo/x.cast` to a copy and showing the assertion fires. Confirm no prior
   assertion was weakened and nothing else in the workflow changed.
8. **Scope and links.** Anything outside the brief's file list is a finding.
   Every relative link in `README.md` must resolve; `wc -w README.md` ≤ 1,250.

## Report — `loop-notes/changelog-security-demo/review.md`

Findings as `file:line — severity (HIGH/MEDIUM/LOW) — problem — required fix`,
then `## Acceptance criteria` (PASS/FAIL/UNTESTABLE per criterion with the
deciding command), then `## Tests that cannot fail`, then `## Verdict`
(`APPROVE` or `CHANGES REQUIRED`, counts by severity).

An honest UNTESTABLE beats a guessed PASS — say exactly what you could not prove
here and what would prove it.
