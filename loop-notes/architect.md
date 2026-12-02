# Architecture Brief: `kpin` README Rewrite (v0.3.0)

**Target worktree:** `/home/tars/Projects/kpin-readme` (branch `readme-user-first`, base `d4ba8d5`)
**Authorized file scope for implementer:**
1. `README.md` — full user-first rewrite per this brief.
2. `kpin/cli.py` — **line 8 only** (module docstring / `kpin --help` preamble, per D2). No other code or parser changes.

**Frozen decisions (binding, do not relitigate):**
- **D1:** Install leads with `uv tool install git+https://github.com/nairraf/kpin.git`. No PyPI command may appear as working today; at most one line may note PyPI is planned. `git clone` + `uv tool install --editable .` stays, demoted to contributing/development. `pipx install git+https://github.com/nairraf/kpin.git` is allowed only if labelled untested/unverified.
- **D2:** KeePassXC is optional (GUI browsing/editing only). `keepassxc-cli` is NOT needed for `kpin init` or any runtime command (`pykeepass` handles KDBX creation and read/write). Fix every false claim in both `README.md` and `kpin/cli.py` line 8 (`kpin --help` preamble).
- **D3:** v0.3.0 surface only. No new commands, flags, features, roadmap, or future-release promises.
- **D4:** Cut the 18-row command table. Keep one "Everyday commands" table (**≤ 8 rows**) and point to `kpin help`, `kpin --help`, and `kpin <command> --help` / `kpin <verb> <noun> --help`. One full command surface in the product, not two in the README.
- **D5:** Nothing shown that was not run. Every command example and every output sample must be produced by running that exact command against the worktree code (`uv run kpin ...` with `HOME=$(mktemp -d)` for vault commands, and isolated `UV_TOOL_DIR`/`UV_TOOL_BIN_DIR` for install/upgrade/uninstall). Illustrative reader-app targets (`./gradlew assembleDebug`, `node app.js`, `./deploy.sh`) must be unambiguously the reader's own command, with the surrounding `kpin` invocation verified via a stand-in executable (D10). Predicted output is banned.
- **D6:** Skimmable in under six minutes (**target 1,080 words; acceptable band 1,000–1,180 words; hard ceiling 1,250 words** counted with `wc -w README.md`, down from 2,463 words today; per-section caps sum to ≤ 1,250).

---

## Context read

### Read

- `~/ai/AGENTS.md` — Global memory governance and PII rules. Imposed: never write real usernames/home paths (e.g. `/home/ian` currently leaked on README lines 251–252) into docs; never write under `~/ai`.
- `~/ai/memory/global/workflow.md` — Cross-model loop, bounded session bootstrap, authority hierarchy (chat > librarian notes > `status.md` > typed notes > `journal.md`), and PII rules (`<user>`/`~`, no machine-specific `/home/<user>` paths). Imposed: follow bounded reads, treat typed specs/constraints over old journal text, keep PII out of README samples.
- `~/ai/memory/projects/kpin/AGENTS.md` — Six non-negotiable design invariants (`run` never prints secrets; `--name` cleans up in `finally` unless `--keep`; 1 DB = 1 trust boundary; single runtime dep `pykeepass`; cross-platform `Path.home()`; mock-vault-first testing). Imposed: never frame shared-DB isolation as a mode; document the mock-vault / safety invariants faithfully.
- `~/ai/memory/projects/kpin/index.md` — Map of active vs. completed/superseded notes. Imposed: identify every binding note and exclude archived/resolved history from active requirements.
- `~/ai/memory/projects/kpin/status.md` — Confirms v0.3.0 (`55979a9` / `d4ba8d5`) is current, PyPI publish is on hold, `run --attach` is validated in the wild on Android/Flutter, `clean_env_extra` allowlist growth is closed, and Windows is unvalidated. Imposed: document v0.3.0 only (D3); do not promise PyPI release dates or roadmap items (`--generate`, `import`/`export`, OS-keychain backend).
- `~/ai/memory/projects/kpin/specs/release.md` — Ground truth on packaging: `uv tool install git+https://github.com/nairraf/kpin.git` verified; wheel verified on Python 3.9 and 3.14; `pipx` unproven on this host; no git tags exist yet (`@v0.3.0` does NOT work); not on PyPI. Imposed: do not show `@v0.3.0` git ref or PyPI install commands; label `pipx` untested (D1).
- `~/ai/memory/projects/kpin/specs/cli.md` — Authoritative v9 CLI contract: `<verb> <noun>` grammar (`add|get|list|rm|mv` × `entry|attribute|attachment|password`), aliases, exit codes (`0`/`1`/`2`, `run` propagates child rc), flags-after-positionals rule, upsert outcomes (`Added`/`Replaced`/`Unchanged`), no positional values (`--value`/`--stdin`/TTY double prompt), empty stdin/prompt refused (`--value ""` allowed), `--as` basename validation, Recycle Bin + `--purge` + `--force`, resolution order (`--config` → `$KPIN_CONFIG` → `--project` → `.kpin` walk-up), `validate` treating empty values as missing. Imposed: every command signature, flag, exit code, and behavior statement in the README must match this spec and `kpin/cli.py`.
- `~/ai/memory/projects/kpin/decisions/cli-grammar.md` — Rationale for `add` as sole write verb, no overwrite confirmation, no positional `VALUE` (Python 3.12 vs 3.14 argparse portability), no two-positional `add attachment` (glob hazard), and `kpin help` for discoverability. Imposed: never show positional values or two-positional `add attachment`; rely on `kpin help` instead of duplicating full grammar prose.
- `~/ai/memory/projects/kpin/decisions/architecture.md` — Storage layout (`~/.config/kpin/{config,projects}.json`, `~/.kpin/<project>.kdbx`, `~/.keys/<project>.key`, `./.kpin`), XDG convention, `keepassxc-cli` explicitly NOT required (`pykeepass` handles everything), and why `kprun`/`SOPS+age` differ. Imposed: keep the "why this exists" distinction crisp and accurate; confirm D2 in architecture.
- `~/ai/memory/projects/kpin/decisions/naming.md` — `kpin` = KeePass + inject. Imposed: no branding drift; no need to spend README words on rejected names.
- `~/ai/memory/projects/kpin/decisions/password-injection-optin.md` — `run --password` is strictly opt-in (`$KPIN_PASSWORD`), never auto-injected. Imposed: state clearly that `run` injects attributes by default and only injects the entry password when `--password` is passed.
- `~/ai/memory/projects/kpin/constraints/security.md` — Non-negotiable agent/human split (`run` never prints secrets; `get`/`env` are human-only, never for agents), keyfiles never synced to cloud, never commit `.kdbx`/`.key`/`.kpin`. Imposed: make the agent-safety split explicit and unmissable.
- `~/ai/memory/projects/kpin/constraints/platform.md` — Primary platforms Linux and macOS (validated); Windows secondary/unvalidated; portable `~` paths in `.kpin`/`projects.json`; `pykeepass` is the only runtime dependency; `python -m kpin` is the checkout dev fallback. Imposed: do not claim Windows is verified; document `~` paths in `.kpin` and `python -m kpin` under development.
- `~/ai/memory/projects/kpin/specs/pykeepass.md` — `pykeepass>=4.0` handles KDBX4 create/read/write directly. Imposed: confirms D2 (`keepassxc-cli` is not used anywhere).
- `~/ai/memory/projects/kpin/specs/run-attach.md` — Exact `--attach NAME:VAR` contract (repeatable, `NAME:VAR` validation, `0600` temp files cleaned up in `finally` unless `--keep`, incompatible with `--output`, composable with `--name`, `--clean-env`, `--password`). Imposed: exact Android/Flutter `--attach` example syntax and constraints.
- `~/ai/memory/projects/kpin/specs/run-clean-env.md` — Exact `CLEAN_ENV_CORE` (7 vars) and `CLEAN_ENV_TOOLCHAIN` (11 vars), 3 extension scopes (global `kpin config clean_env_extra`, per-project `kpin config --local clean_env_extra`, per-invocation `KPIN_CLEAN_ENV_EXTRA`), and union semantics. Imposed: document exact allowlist and scoping without inventing extra vars.
- `~/ai/memory/projects/kpin/specs/scan.md` — `scan audit` checks (DB/keyfile existence, POSIX `0600` perms, `.kpin` gitignored, no `.kdbx`/`.key`/`.keyx`/`.env*` tracked; `--silent` hides `SKIP`; exit `1` on `FAIL`, `0` on `WARN`-only) and `scan history` (bash/zsh/fish, redacted `***`, exit `1` on leak; agent context out of scope). Imposed: accurate scan documentation (plus code check below: must write `kpin scan audit`, NOT bare `kpin scan`).
- `~/ai/memory/projects/kpin/defects/windows-unvalidated.md` — Open backlog limitation: `kpin init` + `run` have not been tested on Windows, and config uses `~/.config/kpin/` rather than `APPDATA`. Imposed: do not present Windows as validated or promise Windows-specific config paths.
- `~/ai/memory/projects/kpin/journal.md` (top 3 entries, 2026-12-01 to 2026-12-02) — Recent v0.3.0 verification evidence, packaging audit, and `--stdin` EOF/redaction fixes. Imposed: confirms `d4ba8d5` state and why `--value` replaced positional values.
- Codebase (`README.md`, `kpin/cli.py`, `kpin/__init__.py`, `pyproject.toml`, `tests/test_*.py`) — Live ground truth for flags, defaults, output strings, and quirks. Discovered three code-level traps to guard against in docs (see `## Risks` and `## Non-goals`):
  1. `kpin/cli.py:8` still says `keepassxc-cli (optional, for init)` (must be fixed per D2).
  2. Bare `kpin scan` (without `audit`) raises `AttributeError: 'Namespace' object has no attribute 'project'` — README must use `kpin scan audit`.
  3. `kpin config show` prints `clean_env_extra=` twice due to duplicate entry in `SETTING_KEYS` (`kpin/cli.py:41`) — do not paste fabricated `config show` output.
  4. `kpin rm password` error string (`kpin/cli.py:1155`) suggests positional `kpin add password ""` (which exits 2); the real blanking syntax is `kpin add password --value ""`.

### Skipped (and why)

- `~/ai/memory/projects/kpin/defects/bin-launcher-duplication.md` — Completed/historical defect in `index.md`'s collapsed history section (skipped per `workflow.md` Session Bootstrap; `bin/kpin` is already deleted and `python -m kpin` verified in `tests/test_commands.py`).
- `~/ai/memory/projects/kpin/defects/pykeepass-empty-property.md` — Completed/historical defect (current empty-property normalization verified directly in `specs/cli.md` and `kpin/cli.py:666,696,788,833`).
- `~/ai/memory/projects/kpin/defects/stdin-abbrev-silent-hang.md` — Completed/historical defect (`allow_abbrev=False` and TTY Ctrl-D hint verified directly in `kpin/cli.py:65-76,519-524`).
- `~/ai/memory/projects/kpin/journal.md` (entries prior to 2026-12-01, sessions 1–6+) — Historical session logs skipped per `workflow.md` Session Bootstrap and Authority Hierarchy; durable decisions already promoted into typed notes.
- `~/ai/memory/projects/kpin/agents/.gitkeep` — Empty directory placeholder.

---

## Reader journey

From landing on GitHub to a real secret injected into a real command (9 concrete steps):

1. **Grasp what kpin is and why to care** — Read the 1-line tagline + 3-bullet "Why kpin" pitch: per-project KeePassXC-format vaults, injects env vars *and* binary files into a single child process without printing secrets to stdout, shell history, or an agent's context.
2. **Confirm prerequisites and platform status** — See immediately in `## Install` that Python 3.9+ and `uv` are all that's required (Linux and macOS validated; Windows unvalidated), and **KeePassXC is optional** (GUI browsing/editing only — `pykeepass` handles KDBX creation and access).
3. **Install and sanity-check the binary** — Copy-paste `uv tool install git+https://github.com/nairraf/kpin.git` and run `kpin --version` → `kpin 0.3.0`. See upgrade/uninstall (and that uninstall keeps vaults/keyfiles intact) right there.
4. **Initialize a vault in a project directory** — Run `kpin init` inside a project folder to create `~/.kpin/<project>.kdbx`, `~/.keys/<project>.key` (`0600`), the registry entry, and `./.kpin`.
5. **Keep `.kpin` out of git** — Add `.kpin` to `.gitignore` right after `init` (machine-local pointer with paths only, no secrets).
6. **Store a first secret safely** — Run `kpin add attribute API_KEY` (prompts twice with no echo, keeping values out of shell history) — or pipe non-interactively with a self-contained literal (`printf %s "my-secret" | kpin add attribute API_KEY --stdin`), noting that `--stdin` reads to EOF (press Ctrl-D on POSIX, or Ctrl-Z then Enter on Windows, if run on a terminal).
7. **Inject the secret into a real command** — Run a self-contained POSIX check (`kpin run -- sh -c 'test -n "$API_KEY" && echo OK'`, noting the `sh -c` probe assumes a POSIX shell) or pass your own app command (`kpin run -- node app.js`) and observe the secret is present in the child env with nothing printed to stdout.
8. **Verify vault contents safely (and know the agent boundary)** — Run `kpin list attributes` (names only) or `kpin validate API_KEY` (exits 0/1) without exposing values, and see right there that `run`/`list`/`validate` are safe for coding agents while `get`/`env` are human-only.
9. **Branch to deeper workflows on demand** — Scroll only if needed: named environments (`--entry prod`/`qa`), binary files/Android builds (`--name` / `--attach NAME:VAR`), returning-user, agent & script/CI lookup (`## Everyday commands & agent safety`), `--clean-env` / `kpin scan`, or vault layout/backup/teammate sharing.

**No-scroll containment requirements:**
- **Steps 2–3 must be self-contained inside `## Install`**: a newcomer must not scroll to another section to learn platform status, whether KeePassXC is required, how to verify the install, or how upgrade/uninstall affects stored vaults.
- **Steps 4–8 must be self-contained inside `## Quick start`**: a first-time reader must go from `kpin init` → gitignoring `.kpin` → storing a secret → injecting it with `kpin run` → verifying with `kpin list`/`validate` without scrolling down to Config resolution, Commands, or Security notes.
- **Reader 2's lookup ("which command do I run, and which must I never hand to an agent?")** must be self-contained inside `## Everyday commands & agent safety` — one scannable agent-safety callout + one ≤8-row mobile-friendly table + accurate help pointers + grammar/script-CI rules.

---

## Section order

Total budget: **target 1,080 words** (acceptable band **1,000–1,180 words**, **hard ceiling 1,250 words** via `wc -w README.md`; per-section caps sum to **1,250**). Current README is 2,463 words; this cuts length by >50% so the entire page skims in **~4–5 minutes** and Sections 1–3 (~355 words, cap 410) answer Reader 1's adoption decision in **< 2 minutes**.

**Mobile readability rule (D11):** Keep table cells short (no long `[--flag]` lists inside table cells; defer optional flags to prose or `--help`) and keep fenced bash lines under ~60 characters where meaning survives (place explanatory comments on preceding lines or prose rather than trailing `# ...`).

| # | Section heading | Purpose | Target words (cap) | Deliberately absent |
|---|---|---|---|---|
| 1 | `# kpin` + lead + 3 bullets (no separate `## The problem` or `## The mental model` headings) | Pitch the value prop and structural difference (env vars + binary files, child-only injection, per-project vault+keyfile isolation) in 15 seconds. | 95 (110) | Competitor essay naming `kprun`/`op run`/`SOPS`/`age`; 3-paragraph "mental model" essay; future vision or roadmap. |
| 2 | `## Install` | Working one-liner (`uv tool install git+https://github.com/nairraf/kpin.git`), `kpin --version`, upgrade/uninstall (explicitly noting `uv tool uninstall kpin` keeps `~/.kpin/`, `~/.keys/`, `~/.config/kpin/`, and `.kpin` intact), platform status (`Linux and macOS validated; Windows unvalidated`), KeePassXC-optional clarification, untested `pipx` alternative, 1-line PyPI-planned note. | 110 (125) | Editable `git clone` developer recipe (moved to Section 9); PyPI install commands; 3-OS KeePassXC install commands (`apt`/`dnf`/`brew`/URL); `@v0.3.0` git tag (does not exist); v0.2 editable-upgrader migration prose (D8). |
| 3 | `## Quick start` | Self-contained, verbatim-runnable zero-to-injected-secret walkthrough on the default entry: `kpin init`, `.gitignore` `.kpin`, `kpin add attribute API_KEY` (interactive prompt + `--stdin` EOF note with Ctrl-D / Ctrl-Z, Enter on Windows, using a literal value `"my-secret"` instead of unset `"$VAL"`), `kpin run -- sh -c '...'` (noting POSIX shell for the probe; illustrative app target clearly labelled as your command), `kpin list attributes` & `kpin validate`. One sentence explaining the default entry. | 150 (175) | Named entries (`--entry`); attachments; `kpin env` / `kpin get` as default quick-start steps (avoid teaching reveal commands first); full flag lists; unset shell variables like `"$VAL"`. |
| 4 | `## Environments (named entries)` | Show how one project vault splits `prod`/`qa` (or per-service credentials) using `kpin add entry` + `--entry NAME` on `add`/`run`, plus 1 line on `add password` and opt-in `run --password` (`$KPIN_PASSWORD`). | 85 (100) | Duplicate `"AI Providers"` + `"API Keys"` secondary examples from old README; `get password` repetition. |
| 5 | `## Files & attachments` | Show binary-file injection: `add attachment PATH [--as NAME]`, single-file `run --name FILE` (`$KPIN_FILE`), Android/Flutter multi-file `run --attach NAME:VAR` (target `./gradlew assembleDebug` clearly framed as the reader's own command), `0600` + auto-cleanup (`--keep`, `--output` incompatibility with `--attach`), and `get attachment NAME --output DIR\|PATH` (refuses TTY without `--output`). | 135 (155) | Attachment rename/delete syntax (covered by `kpin help`/`--help`); pykeepass orphan-binary internals; `--entry "AI Providers"` ceremony where default entry is cleaner. |
| 6 | `## Everyday commands & agent safety` | Reader 2's anchor. Lead with the explicit **Agent safety** split (allow `run`, `list`, `validate`, `status`, `scan audit`; **never** `get` or `env`). Follow with an **8-row maximum** mobile-friendly Everyday commands table (Command / Purpose / Agent-safe), accurate help pointers (`kpin help` for the 9-line task cheat sheet, `kpin --help` for the full command list, and `kpin <command> --help` / `kpin <verb> <noun> --help` for leaf flags such as `kpin rm entry --help` and `kpin scan audit --help`), and concise operational rules: `<verb> <noun>` grammar with **flags after positionals** (`kpin <verb> <noun> <args> [--flags]`; global flags before the verb exit 2), aliases (`ls`, `remove`/`del`, `rename`, `attr`, `attach`, `pw`), upsert outcomes (`Added`/`Replaced`/`Unchanged`), Recycle Bin (`rm entry` / `--purge`), no positional values, exit codes (`0`/`1`/`2`, `run` forwards child code), and a brief **scripts/CI** note (`--` before flagged child commands like `sh -c`/`pytest -q`, `kpin validate` pre-flight to distinguish missing-vault exit `1` from child exit `1`, and `--config`/`$KPIN_CONFIG`/`--project` outside a `.kpin` tree). | 220 (255) | The 18-row full command table (cut per D4); the redundant 6-line `text` example block; long `[--flag]` lists in table cells; legacy v0.2 (`set`/`entry add`) migration history (D8). |
| 7 | `## Clean environments & auditing` | Two tight subsections: **`run --clean-env`** (exact 7 core + 11 toolchain allowlist vars, 3 extension scopes: global `kpin config clean_env_extra`, per-project `--local`, per-invocation `KPIN_CLEAN_ENV_EXTRA`) and **`kpin scan`** (`kpin scan audit [--silent]` and `kpin scan history [--shell bash\|zsh\|fish]`, redacted `***`, exit codes). | 120 (140) | Bare `kpin scan` (crashes in v0.3.0); fabricated `scan history` output containing `/home/ian` or `# pre-v9 line`; agent-context scanning essay; long prose repeating why dirty shells are bad. |
| 8 | `## Vault layout, config & security` | Tight reference: 4-step config resolution order (`--config` → `$KPIN_CONFIG` → `--project` → `.kpin` walk-up; `--project` beats CWD `.kpin`), `.kpin` JSON (portable `~` paths, machine-local, gitignored), `kpin config` (`vault_dir`, `key_dir`, `clean_env_extra`, `--unset`; `~/.config/kpin/` applies on all platforms today), and core security/recovery rules: vaults are **keyfile-only** (`0600`, no master password — losing `~/.keys/<project>.key` permanently locks the `.kdbx`, and `kpin init` will not overwrite an existing vault, so back up keyfiles offline/out-of-band and never sync them to cloud or git); a teammate or second machine either runs `kpin init` for its own vault or receives `.kdbx` and `.key` separately out-of-band and creates a local `.kpin`. | 120 (135) | Duplicating `run`/`get`/`--clean-env` bullets already stated in Sections 5–7; `kpin config show` raw stdout (prints duplicate `clean_env_extra=` in v0.3.0); cross-platform `/home/<user>` legacy fallback internals. |
| 9 | `## Development & license` | Demoted contributor install (`git clone https://github.com/nairraf/kpin.git`, `uv tool install --editable .`), `uv run pytest -q`, `python -m kpin`, MIT license. | 45 (55) | `~/development/kpin` author-specific path; publishing/PyPI instructions; `AGENTS.md`/memory vault references. |

### Exact strings & signatures to use

1. **`kpin/cli.py` line 8 (D2 fix — ONLY edit to `kpin/cli.py`):**
   - Current:
     `Requires: Python 3.9+, pykeepass, keepassxc-cli (optional, for init).`
   - Replacement:
     `Requires: Python 3.9+, pykeepass. KeePassXC is optional (GUI browsing/editing only).`

2. **Install block (D1 + D2 + Findings 4 & 6):**
   ```bash
   uv tool install git+https://github.com/nairraf/kpin.git
   kpin --version
   ```
   Upgrade / uninstall:
   ```bash
   uv tool upgrade kpin
   uv tool uninstall kpin
   ```
   Uninstall note (1 sentence): `uv tool uninstall kpin` removes only the CLI; your vaults (`~/.kpin/`), keyfiles (`~/.keys/`), global config (`~/.config/kpin/`), and project `.kpin` files remain intact unless you delete them manually.
   Untested alternative (must be labelled untested): `pipx install git+https://github.com/nairraf/kpin.git`.
   One-line PyPI note (at most one sentence): e.g. `PyPI publishing is planned; install from GitHub until then.`
   Prerequisites & KeePassXC note: `Requires Python 3.9+ (pykeepass is installed automatically; Linux and macOS validated, Windows unvalidated). KeePassXC is optional — you only need it if you want to browse or edit your .kdbx vault in a GUI.`

3. **Android / multi-attachment example (exact flags from `kpin/cli.py:1597-1602`, D10):**
   ```bash
   kpin add attachment keystore.jks
   kpin add attachment google-services.json
   kpin run \
     --attach keystore.jks:KPIN_KEYSTORE \
     --attach google-services.json:KPIN_GS \
     -- ./gradlew assembleDebug
   ```
   `./gradlew assembleDebug` (and similarly `node app.js` or `./deploy.sh` elsewhere) is an illustrative target-app command — frame it unambiguously as the reader's own command rather than inventing a fake app. During D5 verification, run the exact `kpin` invocation with dummy attachment files and a stand-in executable (`sh -c 'test -s "$KPIN_KEYSTORE" && test -s "$KPIN_GS" && echo OK'`).

4. **Everyday commands table (8 rows max, mobile-short cells per D11):**

   | Command | Purpose | Agent-safe? |
   |---|---|---|
   | `kpin init` | Create vault, keyfile (`0600`), and `.kpin` | Human |
   | `kpin add attribute KEY` | Add or rotate a secret (prompt, `--stdin`, `--value`) | Human / pipe |
   | `kpin add attachment PATH` | Attach or replace a binary file (`--as NAME`) | Human |
   | `kpin add entry TITLE` | Create a named environment entry | Human |
   | `kpin run -- CMD` | Inject secrets (and `--name`/`--attach` files) | **Yes** |
   | `kpin list [NOUN]` | List names only — never values | **Yes** |
   | `kpin validate [KEY...]` | Check required attributes are non-empty | **Yes** |
   | `kpin get` / `kpin env` | Print secret value(s) to stdout | **Never** |

   Followed immediately by 1–2 lines pointing accurately to `kpin help` (task cheat sheet), `kpin --help` (full subcommand list, including `rm`, `mv`, `status`, `config`, `scan`), and `kpin <command> --help` / `kpin <verb> <noun> --help` (e.g. `kpin rm entry --help`, `kpin scan audit --help`) for leaf flags.

5. **Exact `--clean-env` allowlist (from `kpin/cli.py:45-58`):**
   - Core (7): `PATH`, `HOME`, `LANG`, `LC_ALL`, `LC_CTYPE`, `TMPDIR`, `TERM`
   - Toolchain (11, kept if set): `ANDROID_HOME`, `ANDROID_SDK_ROOT`, `ANDROID_USER_HOME`, `ANDROID_NDK_HOME`, `NDK_HOME`, `JAVA_HOME`, `JAVA_TOOL_OPTIONS`, `GRADLE_HOME`, `GRADLE_USER_HOME`, `PUB_CACHE`, `CHROME_EXECUTABLE`
   - Extension scopes (unioned): `kpin config clean_env_extra "VAR1,VAR2"`, `kpin config --local clean_env_extra "VAR1,VAR2"`, `KPIN_CLEAN_ENV_EXTRA=VAR1 kpin run --clean-env -- ...`

6. **Exact config resolution order (from `kpin/cli.py:225-252`):**
   1. `--config <path>`
   2. `$KPIN_CONFIG`
   3. `--project NAME` (registry at `~/.config/kpin/projects.json`)
   4. `.kpin` walked up from the current directory

---

## Cuts

Every cut item and its exact landing place:

| Cut from `README.md` | Where it lands |
|---|---|
| `## The problem` competitor essay naming `kprun`, `op run`, `SOPS`, `age` (lines 7–21) | **The vault** (`~/ai/memory/projects/kpin/decisions/architecture.md` already records "Why not alternatives"); distilled to 3 sharp bullets in the opening lead. |
| `## The mental model` 3-paragraph essay before Install (lines 22–31) | **Folded into sections** (1-line isolation claim in lead; 1-line default-entry note in Quick start; named entries in Section 4) — essay itself goes **nowhere**. |
| Editable-clone install as the primary Install recipe (lines 34–39) | **Moved within README** to Section 9 (`## Development & license`), without the author-specific `~/development/kpin` path. |
| False "KeePassXC needed for `kpin init`" sentence + 3-OS KeePassXC install commands (`apt`/`dnf`/`brew`/URL, lines 41–44) | **Nowhere** (deleted — factually wrong per D2; replaced with 1 truthful line that KeePassXC is optional for GUI browsing/editing). |
| Secondary named-entry examples (`"AI Providers"` and `"API Keys"`, lines 91–100) | **Nowhere** (redundant with the `prod`/`qa` example and 1-line `add password` / `run --password` note). |
| Redundant 6-line `text` command block under `## Commands` (lines 132–139) | **`kpin help`** (`kpin/cli.py:_TASKS` already prints this exact task cheat sheet). |
| 18-row full command reference table (lines 145–166) | **`kpin help`** and **`kpin <command> --help`** (D4: one copy of the full surface in the product; replaced in README by ≤8-row everyday table). |
| Design-doc prose explaining *why* there is no overwrite confirmation prompt (line 141) | **The vault** (`~/ai/memory/projects/kpin/decisions/cli-grammar.md` & `specs/cli.md` already hold the rationale); README states behavior only (`add` upserts and prints `Added`/`Replaced`/`Unchanged`). |
| Verbose `kpin scan history` sample block with `/home/ian/.bash_history` and `# pre-v9 line` (lines 249–253) | **Nowhere** (removes real username PII and internal `pre-v9` jargon; replaced with concise verified command/behavior description). |
| "Agent session context is deliberately out of scope" rationale sentence (line 255) | **The vault** (`~/ai/memory/projects/kpin/specs/scan.md` already records out-of-scope decisions). |
| Standalone `## Security notes` bullet list duplicating points already stated in earlier sections (lines 257–266) | **Folded into Sections 5, 6, and 8** (agent-safety split promoted to Section 6; `0600`/cleanup/TTY guard in Section 5; keyfile-never-sync in Section 8); duplicate bullets go **nowhere**. |
| `kpin env` and `kpin get` inside Quick start (lines 63–66) | **Moved to Section 6** (`Everyday commands & agent safety`), explicitly flagged human-only / never-for-agents, so Quick start teaches safe `list`/`validate`/`run` first. |

---

## Claims to verify

Every factual statement the rewritten README will make must be checked against `kpin/cli.py` and/or by executing the **worktree's code** (`cd /home/tars/Projects/kpin-readme && uv run kpin ...` — never a bare `kpin` from `PATH`, per D12) with a throwaway environment (`HOME=$(mktemp -d)` for vault commands; isolated `UV_TOOL_DIR`/`UV_TOOL_BIN_DIR` in `mktemp -d` for `uv tool` commands). Interactive/TTY claims must either be run under a PTY or cite the exact passing test by name (D12).

| # | Claim in rewritten README | Verification check |
|---|---|---|
| 1 | `uv tool install git+https://github.com/nairraf/kpin.git` installs `kpin` and `kpin --version` prints `kpin 0.3.0` | Run with isolated `UV_TOOL_DIR=$(mktemp -d) UV_TOOL_BIN_DIR=$(mktemp -d)`: `uv tool install git+https://github.com/nairraf/kpin.git` then `"$UV_TOOL_BIN_DIR/kpin" --version`. |
| 2 | Upgrade (`uv tool upgrade kpin`) and uninstall (`uv tool uninstall kpin`) work cleanly, and uninstall leaves `~/.kpin/`, `~/.keys/`, `~/.config/kpin/`, and `.kpin` intact | In the same isolated `UV_TOOL_DIR`/`UV_TOOL_BIN_DIR` + throwaway `HOME=$(mktemp -d)` after an `init`, run `uv tool upgrade kpin` and `uv tool uninstall kpin`; assert rc 0, binary removed, and `~/.kpin/`, `~/.keys/`, `~/.config/kpin/`, and `.kpin` still present. Confirm `which pipx` is absent and labelled untested. |
| 3 | KeePassXC / `keepassxc-cli` is optional; `init` → `add attribute` → `run` works without it, and `kpin --help` says so | Confirm `which keepassxc-cli` fails; in throwaway `HOME=$(mktemp -d)` run `uv run kpin init` → `uv run kpin add attribute ...` → `uv run kpin run -- ...`; run `uv run kpin --help` and confirm line 8 reads `Requires: Python 3.9+, pykeepass. KeePassXC is optional (GUI browsing/editing only).`. |
| 4 | Quick-start flow (`init`, `add attribute`, `run`, `list attributes`, `validate`) succeeds and `run` prints no secret value | Run in throwaway `HOME=$(mktemp -d)` + temp project dir using `uv run kpin ...`; capture stdout/stderr of `uv run kpin run -- sh -c 'test -n "$API_KEY" && echo OK'` and assert secret value absent while child prints `OK`. |
| 5 | `--stdin` reads to EOF (strips one trailing `\n`/`\r\n`, refuses empty input, prints Ctrl-D / Ctrl-Z hint on a TTY); interactive default prompts twice with no echo; positional values are rejected (exit 2) and redacted | Check `kpin/cli.py:474-541,86-102`; run `printf %s "my-secret" \| HOME=... uv run kpin add attribute API_KEY --stdin` and verify roundtrip + `printf '\n' \| ... --stdin` exits 1 + `uv run kpin add attribute API_KEY BADSECRET` exits 2 without echoing `BADSECRET`. For interactive double-prompt & TTY Ctrl-D hint, run under a PTY (`pty.openpty()`) or cite passing tests `tests/test_commands.py::test_set_attribute_prompts_when_interactive`, `test_set_attribute_prompt_mismatch_saves_nothing`, and `test_set_attribute_stdin_tty_explains_eof`. |
| 6 | `.kpin` is machine-local JSON with `~` portable paths (`name`, `db`, `keyfile`, `entry`), contains no secrets, and should be gitignored; vaults are keyfile-only (no master password) and `kpin init` refuses to overwrite an existing vault | Inspect `.kpin` generated by `uv run kpin init` in throwaway home; verify keys & `~/` paths; confirm `create_database(..., keyfile=...)` (`kpin/cli.py:436`) and re-run `uv run kpin init` to verify exit 1 refusal (also `tests/test_init.py::test_init_refuses_existing_vault`); run `uv run kpin scan audit` inside a temp `git init` repo with `.kpin` untracked vs. gitignored vs. tracked. |
| 7 | Config resolution order is (1) `--config PATH`, (2) `$KPIN_CONFIG`, (3) `--project NAME`, (4) `.kpin` walk-up (`--project` beats CWD `.kpin`) | Verify `kpin/cli.py:225-252`; in throwaway home, exercise all 4 precedence levels with `uv run kpin status` (`--config` beating `$KPIN_CONFIG`, `$KPIN_CONFIG` beating `--project`, `--project` beating `.kpin`, and `.kpin` walk-up from a subdir) — also covered by `tests/test_resolve.py::test_kpin_config_flag_takes_priority_over_registry`, `test_kpin_config_env_var_takes_priority_over_registry`, `test_project_flag_beats_local_kpin`, `test_local_vault_file_discovery`. |
| 8 | Aliases: verbs `ls`→`list`, `remove`/`del`→`rm`, `rename`→`mv`; nouns `attr`→`attribute`, `attach`→`attachment`, `pw`→`password`; singular/plural on `list`; flags-after-positionals rule (`kpin --project X run ...` exits 2) | Verify `kpin/cli.py:1075-1084,1402-1403`; run smoke checks with `uv run kpin ls attr`, `uv run kpin add attr`, `uv run kpin rm attr`, and confirm `uv run kpin --project demo status` exits 2. |
| 9 | Exit codes: `0` success, `1` error/missing/audit FAIL/history leak, `2` usage error & removed v9 commands; `run` propagates child's exit code; `--` passes child `-flags`; `validate` pre-flight catches missing secrets before `run` | Verify `kpin/cli.py:80-103,811,837,934,1072,1654-1667`; run `uv run kpin run -- sh -c 'exit 7'` (expect rc 7), `uv run kpin validate MISSING` (expect rc 1), `uv run kpin set attribute X` (expect rc 2). |
| 10 | `add` upserts attributes/passwords/attachments with exact status labels (`Added`/`Replaced`/`Unchanged`, `Set password`/`Password unchanged`, `Attached`/`Replaced attachment`/`Unchanged attachment`); `add entry` is create-only | Run twice with same value, once with new value in throwaway home via `uv run kpin add ...` and capture exact stdout; run duplicate `uv run kpin add entry` and verify rc 1. |
| 11 | `rm entry` moves to KeePassXC Recycle Bin (`--purge` deletes permanently; `--force` required for configured default entry) | Verify `kpin/cli.py:1119-1148`; in throwaway home run `uv run kpin add entry tmp` → `uv run kpin rm entry tmp` (stdout mentions Recycle Bin) → `uv run kpin rm entry tmp --purge` (purged); also run `uv run kpin rm entry default` (expect rc 1 mentioning `--force`) and `uv run kpin rm entry default --force` (expect rc 0). |
| 12 | `run --password` is opt-in (`$KPIN_PASSWORD`), never injected by default | Run `uv run kpin run -- sh -c 'echo "${KPIN_PASSWORD:-UNSET}"'` (expect `UNSET`) vs. `uv run kpin run --password -- sh -c 'test -n "$KPIN_PASSWORD" && echo SET'` (expect `SET`). |
| 13 | `--as` on `add attachment PATH --as NAME` sets stored basename and rejects path traversal; no two-positional form | Run `uv run kpin add attachment <tmpfile> --as renamed.pem`, verify `uv run kpin list attachments` shows `renamed.pem`; check `kpin/cli.py:353-368,610-612,1469-1470`. |
| 14 | `--attach NAME:VAR` syntax (repeatable, single `:`, `[A-Za-z_][A-Za-z0-9_]*`, incompatible with `--output`, composable with `--name` and `--clean-env`) | Verify `kpin/cli.py:725-784`; in throwaway home attach dummy `keystore.jks` + `google-services.json` and run `uv run kpin run --attach keystore.jks:KPIN_KEYSTORE --attach google-services.json:KPIN_GS -- sh -c 'test -s "$KPIN_KEYSTORE" && test -s "$KPIN_GS" && echo OK'`. |
| 15 | Temp-file cleanup: `run --name` and `run --attach` delete temp files on child exit unless `--keep`; note `--output` with `--name` persists to caller's path | Verify `kpin/cli.py:792-818`; in the throwaway `uv run kpin run --name` and `--attach` runs, capture `$KPIN_FILE`/`$KPIN_KEYSTORE` paths and assert they no longer exist after exit (and DO exist with `--keep`). |
| 16 | `0600` file permissions on keyfile (`init`), temp attachments (`run --name`/`--attach`), and extracted attachments (`get attachment --output`, `run --name --output`) | Verify `kpin/cli.py:432,682,751,799`; run `stat -c '%a'` on throwaway keyfile, temp file (inside child), and `--output` extracted file — all must be `600`. |
| 17 | `get attachment` without `--output` refuses an interactive TTY (exits 1) | Verify `kpin/cli.py:672-679` and run under a PTY or cite passing test `tests/test_commands.py::test_get_attachment_refuses_tty_without_output`. |
| 18 | `--clean-env` allowlist (exact 7 core + 11 toolchain vars) and 3-scope union (`config clean_env_extra`, `config --local clean_env_extra`, `KPIN_CLEAN_ENV_EXTRA`) | Verify `kpin/cli.py:45-58,700-722`; run throwaway `PARENT_LEAK=1 MY_EXTRA=ok KPIN_CLEAN_ENV_EXTRA=MY_EXTRA uv run kpin run --clean-env -- sh -c '...'` confirming `PARENT_LEAK` dropped, `MY_EXTRA` + vault secrets kept. |
| 19 | `kpin scan audit [--silent]` and `kpin scan history [--shell bash\|zsh\|fish]` commands, output prefixes (`OK:`/`WARN:`/`FAIL:`/`SKIP:` vs. `WARN <path>: ... ***`), and exit codes | Run `uv run kpin scan audit` and `uv run kpin scan history --shell bash` against a throwaway home with a synthetic `.bash_history` line; confirm redaction (`***`) and exit codes (`0` clean, `1` on leak/FAIL). Confirm README uses `kpin scan audit`, never bare `kpin scan`. |
| 20 | `kpin help`, `kpin --help`, and `kpin <verb> <noun> --help` outputs match what the README promises readers will find there | Run `uv run kpin help`, `uv run kpin --help`, `uv run kpin rm entry --help`, and `uv run kpin scan audit --help`; verify `kpin help` prints the 9-line task cheat sheet + bare vault command names, `kpin --help` prints the subcommand summary, and leaf `--help` shows flags like `--purge`/`--force`/`--silent`. |
| 21 | Every command snippet in `README.md` uses real flags in valid argument order (positionals before flags; `--` before child command on `run`) | Audit every fenced code block in the final `README.md` against `kpin/cli.py:1421-1643`. Execute every self-contained block verbatim via `uv run kpin ...` in a throwaway home; for illustrative reader-app targets (`./gradlew assembleDebug`, `node app.js`, `./deploy.sh`), execute the exact `kpin` command and flags with dummy files and a stand-in executable (`sh -c '...'`) per D10. |

---

## Acceptance criteria

Every criterion is numbered, testable, and quotes the requirement it enforces.

1. **First-time adoption & zero-to-injected-secret on this page alone** *(Prompt: "a first-time reader can install and inject using only this page"; Reader 1)*:
   A reader following Sections 1–3 (`# kpin`, `## Install`, `## Quick start`) can check prerequisites/platform status, install `kpin`, run `kpin init`, add `.kpin` to `.gitignore`, store `API_KEY`, and inject it via `kpin run -- ...` without consulting any later section or external doc.
2. **Every command block verified; self-contained blocks run verbatim** *(Prompt: "no command block fails when run as written"; D5: "Nothing shown that was not run"; D10)*:
   - Every self-contained command block (including all of `## Quick start` — using literal values like `"my-secret"`, never unset `"$VAL"`) executes verbatim with exit code 0 (or its documented exit code) against the worktree (`uv run kpin ...`) in a throwaway `HOME=$(mktemp -d)`.
   - Illustrative reader-app targets (`./gradlew assembleDebug`, `node app.js`, `./deploy.sh`) are clearly framed as the reader's own command, and their exact surrounding `kpin` invocation and flags pass when executed with dummy files and a stand-in executable (`sh -c '...'`).
   - Every output sample shown in `README.md` is verbatim from real execution (no predicted output; no bare `kpin scan`; no `kpin add password ""` positional error; no fabricated `kpin config show` output).
3. **Install leads with git+https one-liner; no working-PyPI claim or non-existent git tag** *(D1: "Install leads with what works today: `uv tool install git+https://github.com/nairraf/kpin.git`. No PyPI command may appear as if it works today; at most one line may say PyPI is planned.")*:
   `## Install` appears before Quick start and opens with `uv tool install git+https://github.com/nairraf/kpin.git`. Zero occurrences of `uv tool install kpin`, `pipx install kpin`, `pip install kpin`, or `@v0.3.0`. At most one line mentions PyPI is planned. If `pipx install git+https://github.com/nairraf/kpin.git` appears, it is explicitly labelled untested. Uninstall explicitly notes vaults/keyfiles/config remain intact. The editable-clone recipe appears only under Development/Contributing.
4. **KeePassXC-optional correction in both README and `--help`** *(D2: "KeePassXC is optional, and the docs are wrong about it... Correct every place that says otherwise, including the `kpin --help` preamble in `kpin/cli.py`.")*:
   - `grep -i 'keepassxc-cli' README.md kpin/cli.py` returns zero matches.
   - Neither `README.md` nor `uv run kpin --help` claims KeePassXC is required for `kpin init`.
   - Both `README.md` and `uv run kpin --help` state KeePassXC is optional (GUI browsing/editing only).
5. **Exact flag & syntax fidelity** *(Prompt: "every flag shown exists with exactly the documented syntax"; D3: "v0.3.0 surface only")*:
   Every command, subcommand, alias, and `--flag` mentioned in `README.md` exists verbatim in `kpin/cli.py:build_parser()` at v0.3.0, with positionals before flags and no invented/future flags or roadmap promises.
6. **Explicit agent-safety split & script/CI guidance** *(Prompt: "the agent-safety split (`run` yes, `get`/`env` never) is explicit"; Reader 2; `constraints/security.md`; Findings 2 & 7)*:
   `## Everyday commands & agent safety` explicitly states that coding agents may run `kpin run` (plus `list`, `validate`, `status`, `scan audit`) and must **never** be given `kpin get` or `kpin env`; it also documents the flags-after-positionals rule and script/CI usage (`--` before flagged child commands, `kpin validate` pre-flight, `--config`/`$KPIN_CONFIG`/`--project`).
7. **Android / `--attach` example matches real flags** *(Prompt: "the Android/`--attach` example matches real flags"; `specs/run-attach.md`)*:
   The multi-attachment example uses `kpin add attachment ...` and repeatable `kpin run --attach NAME:VAR -- ...` matching `kpin/cli.py:1597-1602`, and accurately documents `0600` temp-file cleanup, `--keep`, and `--output` incompatibility with `--attach`.
8. **Command table capped at ≤ 8 rows + accurate help pointers** *(D4: "The 18-row command table is cut. Keep a short 'everyday commands' table (8 rows maximum) and point at `kpin help`"; Finding 7)*:
   The README contains at most one command summary table, with ≤ 8 data rows, and directs readers accurately to `kpin help` (task cheat sheet), `kpin --help` (full subcommand list), and `kpin <command> --help` / `kpin <verb> <noun> --help` (leaf flags).
9. **Skimmable under six minutes (word ceiling)** *(D6; D9: "overall target 1,080 words, acceptable 1,000-1,180, hard ceiling 1,250 counted with `wc -w README.md`")*:
   `wc -w README.md` is **≤ 1,250 words** (target 1,080; acceptable band 1,000–1,180), with Sections 1–3 totaling ≤ 410 words.
10. **No PII or internal version jargon** *(`workflow.md` Privacy & PII; Reader 1 stranger perspective; Finding 11)*:
    Case-insensitive `grep -E '\bian\b|/Users/|/home/|~/development/kpin|pre-v9' README.md` returns zero matches.
11. **All existing tests pass & strict diff scope** *(Prompt rules: "Tests: `cd /home/tars/Projects/kpin-readme && uv run pytest -q` — 149 tests... Run once at the end"; D2; Finding 11)*:
    - `cd /home/tars/Projects/kpin-readme && uv run pytest -q` passes all 149 tests after edits.
    - `git diff kpin/cli.py` modifies **line 8 only** (1 line removed, 1 line added).
    - `git status` shows changes only in `README.md`, `kpin/cli.py`, and `loop-notes/`.
12. **All prose and behavioral claims verified** *(D5; D12; Finding 11)*:
    Every row (1–21) of `## Claims to verify` passes against the final `README.md` and worktree code (`uv run kpin ...`), including prose claims (`--clean-env` 7+11 vars, 4-step config order, `0600` perms, keyfile-only lockout & offline backup/out-of-band sharing, Recycle Bin, `scan` exit codes, flags-after-positionals).
13. **Mobile readability** *(D11: "keep table cells short (no long `[--flag]` lists in cells) and fenced bash lines under ~60 characters where the meaning survives")*:
    No table cell in `README.md` contains a multi-flag `[--...]` signature list, and fenced bash lines stay ≤ ~60 characters wherever meaning survives (with comments on preceding lines or prose rather than trailing `# ...`).

---

## Non-goals

- **Do not change CLI behavior or fix unrelated bugs in `kpin/cli.py`:**
  - Do NOT fix bare `kpin scan` crashing without `audit` (work around it in docs by documenting `kpin scan audit`).
  - Do NOT fix the duplicate `clean_env_extra=` line in `kpin config show` (`SETTING_KEYS` line 41) — simply avoid pasting fake `config show` stdout.
  - Do NOT fix the `kpin rm password` error text (`kpin add password ""` on line 1155).
  - Do NOT rewrite `_TASKS` (`kpin help`) or any subcommand help strings other than line 8 (`__doc__`, per D2).
- **No v0.2 migration or upgrader section (D8):** Do not document upgrading from an old editable checkout or migrating legacy `kpin set` / `kpin entry add` commands in the README (that belongs in a CHANGELOG during the hygiene phase).
- **No packaging or release changes:** Do not edit `pyproject.toml`, create git tags, build wheels, or publish to PyPI.
- **No memory-vault edits:** Never write under `~/ai`, `~/.config/kpin`, `~/.kpin`, or `~/.keys`.
- **No `pipx` or Windows validation:** Do not install `pipx` or `keepassxc-cli`; label `pipx` untested and keep Windows honesty (Linux/macOS validated).
- **No git push, PR, or extra agents.**

---

## Risks

1. **Stale or unrun examples (D5 violation):** Copy-pasting old README blocks without running them would carry forward broken or misleading snippets — notably bare `kpin scan` (raises `AttributeError`), `kpin add password ""` (exits 2), or fabricated `kpin config show` output (hiding the duplicate `clean_env_extra=` line). *Mitigation:* execute every example in `HOME=$(mktemp -d)` and verify every flag against `kpin/cli.py`.
2. **Aspirational install paths (D1 violation):** Slipping `uv tool install kpin`, `pipx install kpin`, or `@v0.3.0` tags into Install or Upgrade breaks for every user today because the package is unpublished and untagged. *Mitigation:* lead with `git+https://github.com/nairraf/kpin.git`, verify in isolated `UV_TOOL_DIR`, and label `pipx` untested.
3. **Second copy of the command surface creeping back (D4 violation):** Expanding the 8-row table with `rm`/`mv`/`config`/`scan` rows or re-adding prose command listings recreates the 3x duplication that bloated the old README to 2,463 words. *Mitigation:* enforce ≤ 8 rows and hard word cap ≤ 1,250 words; offload the full reference to `kpin help`.
4. **Telling users to install something they don't need (D2 violation):** Leaving `keepassxc-cli` in `kpin/cli.py:8` or keeping `apt`/`brew` KeePassXC install instructions in `README.md` creates false installation friction. *Mitigation:* update both files and verify `grep -i keepassxc-cli` is empty.
5. **Losing the "why this exists" hook while cutting length:** Trimming the competitor and mental-model essays too aggressively could leave a dry CLI manual that doesn't explain *why* anyone should adopt `kpin` over `.env` files or env-only injectors. *Mitigation:* keep the three core differentiators front and center in Section 1 (env vars **and** binary files, child-only injection safe for coding agents, structural per-project vault+keyfile isolation).
6. **Subtle inaccuracy on `--output` vs. temp-file cleanup:** Saying "every materialized file is deleted on exit" is false when `--name FILE --output DIR|PATH` is used (`kpin/cli.py:796-804` only adds temp files to `temp_paths`). *Mitigation:* state accurately that temp files (default `--name` and all `--attach`) are auto-deleted on exit unless `--keep`, while `--output` writes to your chosen path (`0600`).
7. **PII / author-centric leftovers:** Carrying over `/home/ian/.bash_history`, `~/development/kpin`, or `# pre-v9 line` makes the README look private and leaks a real username. *Mitigation:* grep final `README.md` for `ian`, `pre-v9`, and `~/development`.
8. **Over-claiming platform support:** Claiming "works on Linux, macOS, and Windows" without noting Windows is unvalidated contradicts `defects/windows-unvalidated.md`. *Mitigation:* state Linux and macOS are validated (Python 3.9+); do not claim Windows validation.

---

## Revision log

1 — accepted — Added keyfile-only lockout warning (no master password, `kpin init` refuses overwrite, offline/out-of-band backup) and teammate/second-machine out-of-band setup to Section 8 and Claims to verify Row 6.
2 — accepted — Assigned flags-after-positionals rule (`kpin <verb> <noun> <args> [--flags]`) and script/CI usage (`--` before flagged child commands, `kpin validate` pre-flight, `--config`/`$KPIN_CONFIG`/`--project`) to Section 6, Claims to verify Rows 8–9, and AC #6.
3 — accepted — Aligned word budget across D6, Section order, and AC #9 to target 1,080 (acceptable 1,000–1,180, hard ceiling 1,250), expanded Section 6 to 220 (cap 255), tightened Sections 7–8 (120/140 and 120/135), and verified per-section caps sum to 1,250 (D9).
4 — accepted — Added one sentence in Section 2 (`Exact strings #2`), Claims to verify Row 2, and AC #3 noting `uv tool uninstall kpin` preserves `~/.kpin/`, `~/.keys/`, `~/.config/kpin/`, and `.kpin` files.
5 — accepted — Shortened column-1 table cells in `Exact strings #4` (removed long `[--flag]` lists), shortened Quick start `sh -c` example, and added mobile readability (short cells, bash lines ≤ ~60 chars) to Section order and AC #13 (D11).
6 — accepted — Moved `(Linux and macOS validated; Windows unvalidated)` up front into Section 2 (`## Install`), added `(Ctrl-Z, Enter on Windows)` and POSIX-shell `sh -c` note to Section 3 (`## Quick start`), and noted `~/.config/kpin/` applies everywhere today in Section 8.
7 — accepted — Updated D4, Section 6 (`Exact strings #4`), Claims to verify Row 20, and AC #8 to distinguish `kpin help` (task cheat sheet), `kpin --help` (full command list), and `kpin <command> --help` / `kpin <verb> <noun> --help` (leaf flags).
8 — accepted — Updated all local verification commands in `## Claims to verify` to run worktree code via `uv run kpin ...` (never bare `kpin`), added PTY or named-test checks for interactive/TTY claims (Rows 5 & 17), full 4-level config precedence (Row 7), and `rm entry default` with/without `--force` (Row 11) (D12).
9 — accepted — Separated self-contained verbatim-runnable blocks (using literal `"my-secret"` instead of unset `"$VAL"`) from clearly framed illustrative reader-app commands (`./gradlew assembleDebug`, `node app.js`, `./deploy.sh`) whose `kpin` flags are verified via stand-in executables in D5, `Exact strings #3`, Claims Row 21, and AC #2 (D10).
10 — declined — Per D8, README speaks to a new reader; v0.3.0 breaking rename and old editable-checkout upgrade notes belong in a CHANGELOG during the post-loop hygiene phase, not in the README.
11 — accepted — Added `@v0.3.0` ban to AC #3, broadened AC #10 PII regex (`\bian\b`, `/Users/`, `/home/`), added single-line `git diff kpin/cli.py` scope check to AC #11, and added AC #12 requiring all rows of `## Claims to verify` (including prose claims) to pass.
