RULES — apply to everything below, verbatim.

- Read-only context: `~/ai/memory/projects/kpin/` (`index.md`, `status.md`,
  `specs/cli.md`, `specs/release.md`, `constraints/security.md`,
  `constraints/platform.md`) and `~/ai/memory/global/workflow.md`. Never write
  under `~/ai`, `~/.config/kpin`, `~/.kpin` or `~/.keys`.
- Write only inside `/home/tars/Projects/kpin-docs`. Scope is exactly the file
  list in the brief: `scripts/changelog.py`, `tests/test_changelog.py`,
  `CHANGELOG.md`, `SECURITY.md`, `demo/demo.sh`, `demo/demo.cast`,
  `demo/README.md`, `docs/demo.gif`, `README.md`, `.github/workflows/ci.yml`
  (sdist assertions only).
- Do not start other agents. **Do not push, tag or open a PR.**
- Any `kpin` command needs `HOME=$(mktemp -d)`.
- Demo tooling is already installed on this host, by absolute path:
  `/home/tars/.local/bin/asciinema` (2.4.0) and `/home/tars/.local/bin/agg`
  (1.9.0). `agg` is **not** to be committed to the repo.
- Tests: `cd /home/tars/Projects/kpin-docs && uv run pytest -q` — 156 existing,
  ~4 minutes. Also run the new file alone while iterating, and once under
  `uv run --python 3.9`.

# ROLE: implementer

Read `loop-notes/changelog-security-demo/architect.md`. It is adjudicated: the
changelog format, the commit-type mapping, the tag boundary rules, the 13 tests,
the SECURITY.md outline and the demo script are all decided. Build exactly that.

## Order of work

1. **TDD for the generator.** Write the 13 tests first and run them against a
   missing `scripts/changelog.py` — record the red output (import error is
   acceptable evidence only for the first test; every later test must be run red
   against a partly-implemented script as it grows, and the ones that pin subtle
   behaviour — breaking-footer extraction from `55979a9`, `--no-merges`,
   `%H[:7]`, tag ordering, idempotency — must be seen failing for a *reason*,
   not an import error). Then implement, then run green.
2. `SECURITY.md` exactly per the outline.
3. `demo/demo.sh`, record `demo/demo.cast`, render `docs/demo.gif`, write
   `demo/README.md`, and run the brief's post-render assertions.
4. The three README lines and the sdist assertion extensions in `ci.yml`.
5. Regenerate `CHANGELOG.md` **as the last step before your final commit**, then
   confirm `python3 scripts/changelog.py --check` exits 0 on the committed file.

## Things that will be checked and must be true

- `python3 scripts/changelog.py` twice → byte-identical file (`sha256sum`).
- The real history's output matches the brief's worked example in substance:
  `55979a9` appears **once** under `Breaking Changes` with a sub-bullet, and
  `149 tests pass.` is nowhere in the file; the five early non-conventional
  commits appear under `Other`; `chore:`/`docs:`/`ci:` noise is absent.
- `--check` exits 1 on a stale file, 0 on the committed one.
- No new dependency: `git diff --stat -- pyproject.toml uv.lock` is empty.
- Python 3.9: `uv run --python 3.9 pytest tests/test_changelog.py -q` green.
- Demo: `demo.cast` final timestamp 15–25 s, `docs/demo.gif` < 1,572,864 bytes,
  zero `/home/` or `/Users/` strings in the cast, `MOCK_API_KEY` only.
- `wc -w README.md` ≤ 1,250, and `git diff cced977 -- README.md` touches no line
  of `## Install` or the platform sentence.
- The `package` job's sdist guards now forbid `demo`, `docs`, `scripts`,
  `.gif`, `.cast` — and you ran that job's steps locally to prove it still passes.

## Report — `loop-notes/changelog-security-demo/coder.md`

- The red-then-green evidence for the generator, per test, with real output.
- Every acceptance criterion → the command and its output.
- The demo transcript (from `asciinema cat demo/demo.cast` or the raw events) so
  the requester can see exactly what the GIF shows.
- The `package` job replay transcript.
- Anything in the brief that did not survive contact with reality — reported, not
  worked around. If a decided detail is wrong, say so and show why; do not
  silently deviate.
