# Coder report: README rewrite (v0.3.0)

## Scope

Changed exactly:

- `README.md` — full rewrite per `loop-notes/architect.md`.
- `kpin/cli.py` — line 8 only (one line changed relative to base `d4ba8d5`).
- `loop-notes/coder.md` — this report.

During the session an external local commit appeared in the worktree:

```
f7c36a2 docs: rewrite README for a first-time user, correct the KeePassXC claim
Author: TARS <tars@local>
```

I did not create, amend, push, tag, or publish it. It contains the first-pass README, the `kpin/cli.py` line-8 fix, and the loop notes; my later prose/count edits to `README.md` and this report remain uncommitted. `git status --short` now reads:

```
 M README.md
 M loop-notes/coder.md
?? loop-notes/review.md
```

(`loop-notes/review.md` is the reviewer's file from this round.)

`git diff d4ba8d5..HEAD --stat -- kpin/cli.py` is still exactly `1 file changed, 1 insertion(+), 1 deletion(-)` (line 8 only).

## Verification method

Every runnable block was executed with a throwaway `HOME=$(mktemp -d)`, using the worktree's code. Because `uv run` must be invoked inside the project, the README's bare `kpin` was mapped through a shell function that preserves the caller's cwd:

```bash
kpin() { uv run --project /home/tars/Projects/kpin-readme kpin "$@"; }
```

Install/upgrade/uninstall used isolated `UV_TOOL_DIR` and `UV_TOOL_BIN_DIR` in fresh temp dirs. No commands touched the real vault, `~/.config/kpin`, `~/.kpin`, or `~/.keys`.

`keepassxc-cli` is **not installed** on this host (`command -v keepassxc-cli` → not found), and `kpin init` / `add` / `run` worked without it. `pipx` is also not installed, so the `pipx` line is labelled "untested" in the README and was not run.

## Acceptance criteria and evidence

### AC 1 — first-time adoption / zero-to-injected-secret from Sections 1–3

The `## Quick start` block was run verbatim from an empty temp project directory (`sample-project`):

```
$ kpin init
Created /tmp/opencode/review-quick-6HqXsD/sample-project/.kpin
Created vault: /tmp/opencode/review-quick-6HqXsD/home/.kpin/sample-project.kdbx
Keyfile: /tmp/opencode/review-quick-6HqXsD/home/.keys/sample-project.key (keep secret, never sync)
Entry: 'default'
$ printf '.kpin\n' >> .gitignore
$ printf %s "my-secret" | kpin add attribute API_KEY --stdin
Added API_KEY on 'default'
$ kpin run -- sh -c 'test -n "$API_KEY" && echo OK'
OK
$ kpin list attributes
API_KEY
$ kpin validate API_KEY
API_KEY: present
```

Artifacts after the block:

```
$ cat .kpin
{
  "name": "sample-project",
  "db": "~/.kpin/sample-project.kdbx",
  "keyfile": "~/.keys/sample-project.key",
  "entry": "default"
}
$ stat -c '%a %n' "$HOME/.keys/sample-project.key" "$HOME/.kpin/sample-project.kdbx"
600 /tmp/opencode/review-quick-6HqXsD/home/.keys/sample-project.key
664 /tmp/opencode/review-quick-6HqXsD/home/.kpin/sample-project.kdbx
```

### AC 2 — every command block verified; illustrative targets framed and exercised with stand-ins

All nine `bash` blocks in the final README were exercised; the Development block's `uv run pytest -q` line was handled by the final gate rather than re-run in the clone. Blocks and results:

| README block | Actual result |
|---|---|
| `uv tool install git+https://github.com/nairraf/kpin.git` + `kpin --version` | installed 13 packages; `kpin 0.3.0`, rc 0 (isolated tool dirs) |
| `uv tool upgrade kpin` + `uv tool uninstall kpin` | `Nothing to upgrade`; `Uninstalled 1 executable: kpin`; binary removed; `~/.kpin`, `~/.keys`, `~/.config/kpin`, `.kpin` all still present |
| `## Quick start` block | exact output above; rc 0 for each step |
| `## Environments` block | `Created entry 'prod'`, `Created entry 'qa'`, `Added API_KEY on 'prod'`, `Added API_KEY on 'qa'` |
| `## Files & attachments` block | `Attached server.pem to 'default'`, `Attached keystore.jks to 'default'`, `Attached google-services.json to 'default'` |
| multi-`--attach` block | run with a stand-in `./gradlew`; printed `600`, `600`, `GRADLE-OK`, rc 0 |
| `## Clean environments` config block | `clean_env_extra=MY_TOOL_VAR` twice, rc 0 |
| `## Vault layout` config block | `vault_dir=~/.kpin`, `key_dir=~/.keys`, `Unset key_dir`, rc 0 |
| `## Development` block | `git clone` + `uv tool install --editable .` succeeded; installed `kpin --version` → `kpin 0.3.0`. The block's `uv run pytest -q` line was **not re-run in the clone**; the same command was run once as the final worktree gate (see below), per the “run tests once” rule. |

Illustrative reader commands in the README are explicitly marked "(your command)" or shown as the app's own target (`./gradlew assembleDebug`). Their `kpin` invocations were exercised with stand-ins:

```
$ kpin run --name server.pem -- ./start.sh
600
START-OK
$ kpin run --name server.pem --output out -- sh -c 'test -s "$KPIN_FILE" && echo OUT-OK'
OUT-OK
$ stat -c '%a %n' out/server.pem
600 out/server.pem
$ kpin run --attach keystore.jks:KPIN_KEYSTORE --attach google-services.json:KPIN_GS -- ./gradlew assembleDebug
600
600
GRADLE-OK
$ MY_TOOL_VAR=ok KPIN_CLEAN_ENV_EXTRA=MY_TOOL_VAR kpin run --clean-env -- ./build.sh
BUILD-OK
```

Output samples in the README are verbatim: `kpin 0.3.0` (actual install), and the `.kpin` JSON (actual file written by `init`). No `kpin config show` output is pasted.

### AC 3 — install leads with the git+https one-liner; no working-PyPI claim or fake tag

`## Install` opens with:

```
uv tool install git+https://github.com/nairraf/kpin.git
kpin --version
```

`grep -nE 'uv tool install kpin|pipx install kpin|pip install kpin|@v0\.3\.0' README.md` → no matches. The only PyPI mention is one sentence: "PyPI publishing is planned; install from GitHub until then." The `pipx` line is labelled "untested". The editable clone appears only in `## Development & license`.

Uninstall preservation was checked directly:

```
KEPT /tmp/.../home/.kpin
KEPT /tmp/.../home/.keys
KEPT /tmp/.../home/.config/kpin
KEPT /tmp/.../proj/.kpin
```

### AC 4 — KeePassXC optional, corrected in README and `--help`

```
$ grep -in 'keepassxc-cli' README.md kpin/cli.py
(no matches)
$ uv run kpin --help | grep -n '^Requires:'
9:Requires: Python 3.9+, pykeepass. KeePassXC is optional (GUI browsing/editing only).
```

`kpin init` → `add` → `run` all succeeded while `keepassxc-cli` was absent. The old "needed for `kpin init`" claim is gone from both files.

### AC 5 — exact flag and syntax fidelity

Every flag/command shown was checked against `build_parser()` and executed. Spot checks:

```
$ kpin rm entry --help
usage: kpin rm entry [-h] [--project PROJECT] [--config CONFIG] [--purge]
                     [--force]
                     title
...
  --purge            delete permanently (no bin)
  --force            allow removing the configured entry

$ kpin scan audit --help
usage: kpin scan audit [-h] [--silent] [--project PROJECT] [--config CONFIG]
...
  --silent           suppress SKIP lines
```

No invented commands, flags, roadmap items, or future-release promises. Aliases (`ls`, `remove`/`del`, `rename`, `attr`, `attach`, `pw`) were run successfully. Flags-before-verb was confirmed to exit 2:

```
$ kpin --project beta status
kpin: error: argument <verb> <noun>: invalid choice: 'beta' ...
rc=2
```

### AC 6 — explicit agent-safety split and script/CI guidance

README text states agents may run `kpin run`, `list`, `validate`, `status`, `scan audit`, and must never be given `get` or `env`. The README also states the `<verb> <noun>` grammar, "Positionals precede flags", upsert outcomes, Recycle Bin/`--purge`, no positional values, aliases, exit codes, `--` before flagged child commands, `kpin validate` pre-flight, and `--config`/`$KPIN_CONFIG`/`--project` outside a `.kpin` tree.

Behaviour checks:

```
$ kpin run -- sh -c 'exit 7'; echo rc=$?
rc=7
$ kpin validate NOPE; echo rc=$?
NOPE: missing
rc=1
$ kpin set attribute X; echo rc=$?
kpin: error: 'set' was replaced. Use: kpin add attribute KEY ...
rc=2
```

`kpin run` emitted no secret value (checked by capturing stdout+stderr and searching for the stored value: `NO LEAK`).

### AC 7 — Android / `--attach` example matches real flags

README uses `kpin add attachment ...` and repeatable `kpin run --attach NAME:VAR -- ...`. Verified:

```
$ kpin run \
    --attach keystore.jks:KPIN_KEYSTORE \
    --attach google-services.json:KPIN_GS \
    -- ./gradlew assembleDebug
600
600
GRADLE-OK
```

Temp-file mode was `600`; both files were gone after exit. `--keep` kept a `600` file. `--output` with `--attach` failed honestly:

```
--output is not compatible with --attach (a single --output can't address multiple files); use --keep to persist temp files
rc=1
```

### AC 8 — command table ≤ 8 rows plus accurate help pointers

`grep -c '^| `kpin' README.md` → `8`. The README points to `kpin help` (task cheat sheet), `kpin --help` (command list), and `kpin <command> --help` or `kpin <verb> <noun> --help` for flags. `kpin run --help` was checked for single-word command flags; `kpin rm --help` does **not** show `--purge`/`--force`, so the page points at `kpin rm entry --help`.

### AC 9 — word ceiling

```
$ wc -w README.md
1148 README.md
```

Per-section counts after the cold-review round (target/cap in parentheses):

```
  73  # kpin (95/110)
 107  Install (110/125)
 158  Quick start (150/175)
  97  Environments (85/100)
 149  Files & attachments (135/155)
 252  Everyday commands & agent safety (220/255)
 140  Clean environments & auditing (120/140)
 135  Vault layout, config & security (120/135)
  29  Development & license (45/55)
```

Sections 1–3 total 338 words (cap 410). Total 1148 is inside the acceptable 1,000–1,180 band and below the 1,250 hard ceiling; it is **≤ 1,180** as D15 requires.

### AC 10 — no PII or internal version jargon

```
$ grep -Ein '\bian\b|/Users/|/home/|~/development/kpin|pre-v9' README.md
(no matches)
```

### AC 11 — tests pass and diff scope

```
$ cd /home/tars/Projects/kpin-readme && uv run pytest -q
149 passed in 276.07s (0:04:36)
```

`git diff d4ba8d5..HEAD --stat -- kpin/cli.py` → `1 file changed, 1 insertion(+), 1 deletion(-)`; the only hunk is line 8. At the base-to-HEAD level the only touched files are `README.md`, `kpin/cli.py`, and the loop notes; the current working tree adds only further prose/count edits to `README.md` and `loop-notes/coder.md`.

### AC 12 — all prose and behavioural claims verified

Key executions beyond the block table:

- **Config resolution** (all four levels, in a throwaway home with `alpha`/`beta` vaults):
  - `KPIN_CONFIG=<beta> kpin status --config <alpha>` → `project: alpha`
  - `KPIN_CONFIG=<alpha> kpin status --project beta` → `project: alpha`
  - inside `alpha`’s tree, `kpin status --project beta` → `project: beta`
  - from `alpha/sub/dir`, bare `kpin status` → `project: alpha`
- **`--stdin` to EOF**: `printf %s "my-secret" | kpin add attribute API_KEY --stdin` stored the value; empty stdin → `kpin: Empty value; nothing saved`, rc 1; positional value → rc 2 with `***` redaction; `--value` + `--stdin` → rc 1.
- **Interactive prompt**: under a PTY, `Value for PROMPTED:` / `Repeat Value for PROMPTED:` then `Added PROMPTED on 'default'`; the value was not echoed. `--stdin` on a TTY printed the Ctrl-D / Ctrl-Z hint and read to EOF.
- **Upserts**: same value twice → `Unchanged`; changed value → `Replaced`; new key → `Added`. Password: `Set password` then `Password unchanged`. Duplicate `add entry` → rc 1.
- **Recycle Bin**: `kpin rm entry tmp` → `Moved entry 'tmp' to the Recycle Bin`; `--purge` → `Purged entry 'tmp'`. `rm entry default` → rc 1 telling the user to pass `--force`; with `--force` → rc 0.
- **`--as`**: `add attachment server.pem --as alternate.pem` → `Attached alternate.pem`; `--as ../evil.pem` → `Unsafe attachment name '../evil.pem'`, rc 1.
- **Modes**: keyfile `600` (`kpin/cli.py:432`), `run --name` temp `600`, `--attach` temps `600`, extracted `get attachment --output` `600` (`kpin/cli.py:682`), `run --name --output` `600` (`kpin/cli.py:799`).
- **Cleanup**: `$KPIN_FILE` and both `$KPIN_KEYSTORE`/`$KPIN_GS` paths were gone after exit; `--keep` kept the `run --name` temp file.
- **`get attachment` TTY guard**: under a PTY without `--output` → `Refusing to write binary attachment to a terminal...`, rc 1 (`kpin/cli.py:672-679`).
- **`run --password` opt-in**: default run printed `UNSET`; `--password` printed `SET` (`kpin/cli.py:789-790`).
- **`--clean-env`**: parent leak dropped; vault secret preserved; global, per-project (`.kpin`), and `KPIN_CLEAN_ENV_EXTRA` extras all kept (`kpin/cli.py:45-58,700-722`).
- **`scan audit`**: clean setup → six `OK` lines, rc 0; tracked `.kpin` → `FAIL: .kpin is tracked in git: ...`, rc 1; non-git → `SKIP: not a git repo — skipping git checks`, hidden by `--silent`.
- **`scan history`**: safe lines → `OK: no leaked kpin secrets in ...`, rc 0; leaky lines → `WARN ...: kpin add attribute API_KEY ***`, rc 1.
- **`--version`**: `kpin 0.3.0`, rc 0 (`kpin/cli.py:1428`).

### AC 13 — mobile readability

Every fenced `bash` block was measured: longest line is 58 characters; zero lines exceed 60. No table cell contains a multi-flag `[--...]` signature list.

## Ambiguities and findings (code wins where it disagrees)

1. **Interactive quick-start block cannot execute non-interactively.** The brief asks for `kpin add attribute API_KEY` (double prompt) plus a `--stdin` note, but AC #2 also requires the block to run verbatim. A prompting command cannot run in a non-TTY harness. Resolution: the fenced block uses a literal value through `printf %s "my-secret" | kpin add attribute API_KEY --stdin`; the echo-free double prompt is described in prose and was verified separately under a PTY. This follows Brief revision 9 (“literal values like `"my-secret"`, never unset `"$VAL"`”).

2. **`kpin config vault_dir ~/.kpin` shell-expands to an absolute path.** `cmd_config` stores `args.value` verbatim (`kpin/cli.py:1349-1356`), so unquoted `~` becomes `/home/<user>/.kpin` and is not portable. Resolution: the README quotes the value (`kpin config vault_dir "~/.kpin"`), which stores literal `~/.kpin` and was verified. This is a real behaviour difference from the brief’s unquoted example, not an invented flag.

3. **`KPIN_CLEAN_ENV_EXTRA` only preserves a variable that is already set.** `_clean_env` copies allowlisted vars from `os.environ` only if present (`kpin/cli.py:717-719`). Resolution: the README’s one-off example sets both sides (`MY_TOOL_VAR=ok KPIN_CLEAN_ENV_EXTRA=MY_TOOL_VAR kpin run ...`). The brief’s shorter `KPIN_CLEAN_ENV_EXTRA=VAR1 ...` form would drop the variable unless the parent already had it.

4. **`--` before a flagged child command is recommended, not strictly required.** `argparse.REMAINDER` means `kpin run sh -c 'exit 7'` also works (verified rc 7). The README therefore says to put `--` before a child command with its own flags, without claiming that omitting it fails.

5. **Bare `kpin scan` crashes in v0.3.0** (`AttributeError: 'Namespace' object has no attribute 'project'`, confirmed). Per the brief’s non-goals, the code was not fixed; the README always uses `kpin scan audit` / `kpin scan history`.

6. **`kpin config show` prints `clean_env_extra=` twice** (duplicate in `SETTING_KEYS`, `kpin/cli.py:41`). Not fixed, and no `config show` output is pasted into the README.

7. **`kpin rm password` error text points at positional `kpin add password ""`** (`kpin/cli.py:1152-1156`), which exits 2. Not fixed; the README does not reproduce that suggestion.

8. **File modes not claimed as `0600`.** `.kpin` was `664` and the `.kdbx` was `664` in the throwaway run; the README claims `0600` only for the keyfile, temp attachments, and extracted attachments, which were all `600`.

## Cold-review round (README only, per `loop-notes/review.md`)

All accepted findings were applied. `kpin/cli.py` was not touched this round.

- **D13 / Low (plain language):** restored "walked up from the current directory" (removed `CWD`).
- **D14 / mental model:** `## Quick start` now states "An attribute's name becomes its environment variable name." beside the default-entry sentence.
- **Medium (README:40, `cd my-project`):** removed `cd my-project`; the block now runs in the project directory the reader is already in, matching line 37. Re-run verbatim from an empty `sample-project` directory:

  ```
  $ kpin init
  Created .../sample-project/.kpin
  Created vault: .../home/.kpin/sample-project.kdbx
  Keyfile: .../home/.keys/sample-project.key (keep secret, never sync)
  Entry: 'default'
  $ printf '.kpin\n' >> .gitignore
  $ printf %s "my-secret" | kpin add attribute API_KEY --stdin
  Added API_KEY on 'default'
  $ kpin run -- sh -c 'test -n "$API_KEY" && echo OK'
  OK
  $ kpin list attributes
  API_KEY
  $ kpin validate API_KEY
  API_KEY: present
  ```

  The prose now names the vault generically as `~/.kpin/<project>.kdbx`, since the directory is the reader's own.
- **Low (README:110, help pointers):** added `kpin <command> --help` alongside `kpin <verb> <noun> --help`; `kpin run --help` was run and lists `--name`, `--attach`, `--output`, `--keep`, `--clean-env`, `--password`.
- **Low (README:112, grammar accuracy):** upsert wording is scoped to `add attribute`; `add entry` is called create-only; `rename` is now shown as an alias of `mv`, naming the canonical verb.
- **Low (README:22, prerequisites):** now says Python 3.9+ and `uv`.
- **Low (README:44, POSIX shell):** added "(`sh -c` assumes a POSIX shell.)".
- **Low taste (README:127):** `./build.sh` is now labelled "(your command)", like the other illustrative targets.
- **D15 (counts):** final `wc -w` and per-section counts are in AC 9 above. Total is **1,148 words ≤ 1,180**.
- **D16 (no extra code):** no doc-smoke test, CI file, or other code was added.

## Final test run

```
149 passed in 276.07s (0:04:36)
```

After the test run, the only README changes are prose-only clarifications and the accepted cold-review fixes (D13–D16); no code changed, and pytest does not read `README.md`.

## Not verified

- `pipx install git+https://github.com/nairraf/kpin.git` — `pipx` is not installed on this host; the README labels it untested.
- Windows behaviour — not validated by the project and not run here; README says “Windows unvalidated”.
- `uv run pytest -q` inside the fresh Development-section clone — deliberately not re-run there, because the task requires the test suite to run once at the end against the worktree. The clone + editable install + `kpin --version` were run.
- Any real user vault, real `~/.config/kpin`, `~/.kpin`, or `~/.keys`; all commands used throwaway homes.

## Note on the edit tool

The Python save path reformatted one unrelated `raise` statement in `kpin/cli.py`. I reverted that hunk with `git checkout -- kpin/cli.py` and re-applied only line 8 via a byte-for-byte script, then confirmed `git diff -- kpin/cli.py` contains exactly the one line change.
