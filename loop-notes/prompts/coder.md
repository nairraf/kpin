RULES — apply to everything below, verbatim.

- Read-only context: `~/ai/memory/projects/kpin/` (`index.md`, `status.md`,
  `specs/release.md`, `specs/cli.md`, `decisions/cli-grammar.md`,
  `decisions/architecture.md`, `constraints/security.md`,
  `constraints/platform.md`) and `~/ai/memory/global/workflow.md`.
  Never write under `~/ai`, `~/.config/kpin`, `~/.kpin` or `~/.keys`.
- Write only inside `/home/tars/Projects/kpin-readme`. Scope: `README.md` plus
  the `kpin --help` preamble line in `kpin/cli.py` that claims `keepassxc-cli`
  is needed for `init`. Nothing else.
- Tests: `cd /home/tars/Projects/kpin-readme && uv run pytest -q` — 149 tests,
  about 4.5 minutes. Run once at the end.
- **Every kpin example must be executed** with a throwaway home:
  `export HOME=$(mktemp -d)` in a subshell, so vault/keyfile/registry land
  there. Never run `kpin init` / `kpin add` against the real vault.
- `keepassxc-cli` is NOT installed here and is NOT needed — `kpin init` works
  because pykeepass creates the database. Do not install it, and do not
  "work around" its absence by changing the README's claim.
- Do not touch the version, tag, publish, push or open a PR.
- Do not start other agents.

# ROLE: implementer

Read `loop-notes/architect.md` (the brief) and `loop-notes/brief-review.md` (its
review, already adjudicated by the requester — the brief you follow is the one on
disk now). Then implement the README rewrite exactly as briefed.

## What to produce

1. `README.md` rewritten to the brief's section order and word targets.
2. The `kpin --help` preamble corrected in `kpin/cli.py` (it currently reads
   `Requires: Python 3.9+, pykeepass, keepassxc-cli (optional, for init)`).
   Only that line and its immediate wording; no other code change.
3. `loop-notes/coder.md`.

## How to verify each block — this is the part that matters

For **every** `bash` block and every shown output in the README:

- run it in `$(mktemp -d)` with `HOME` pointed there, using the worktree's own
  `uv run kpin ...` (not an installed binary), and paste the **actual** terminal
  output into `loop-notes/coder.md`;
- where the block installs the tool, run the install in an isolated
  `UV_TOOL_DIR`/`UV_TOOL_BIN_DIR` and say whether it worked;
- if a block cannot be run as written on this host (e.g. `pipx` is not
  installed), say so in the note and make the README label it honestly — never
  present an unrun command as verified.

Also check, by running or by reading the code, the claims the brief lists: config
resolution order, aliases, `--stdin` to EOF, exit codes, temp-file cleanup,
`0600` modes, `--as`, `--attach NAME:VAR`, `--clean-env`, `.kpin` gitignore
advice, `--version`.

## Report — `loop-notes/coder.md`

- The brief's acceptance criteria with the evidence for each (command run →
  actual output or file:line).
- Any brief ambiguity you hit, and how you resolved it — **report it, do not
  silently invent behaviour.** If the brief and the code disagree, the code wins
  and the disagreement is a finding.
- The final test run's summary line.
- Anything you could not verify, stated plainly.

Do not edit the brief, `loop-notes/brief-review.md`, or `AGENTS.md` (there is
none in this workspace).
